import random
import time

import httpx
from casc_ai.readings import read, rule_digest
from casc_ai.rules import STATES
from casc_ai.schema import Reading
from common.api import Problem, digest
from django.conf import settings
from django.core.cache import cache

from .models import ThresholdRule, WarningAssessment, WarningPolicy

CACHE_TTL_SECONDS = 600
CACHE_JITTER_SECONDS = 60
LOCK_SECONDS = 12
POLL_ATTEMPTS = 10
POLL_INTERVAL_SECONDS = 0.05


def configuration(snapshot, policy=None, overrides=()):
    kind = snapshot.payload["event"]["disaster_type"]
    policy = policy or WarningPolicy.objects.filter(event_type=kind, is_active=True).first()
    if not policy or policy.event_type != kind:
        raise Problem("missing_policy", "该灾种没有可用的策略", 409)
    qs = ThresholdRule.objects.filter(event_type=kind)
    rules = {r.metric_key: r for r in qs.filter(is_active=True)}
    selected = {r.metric_key: r for r in qs.filter(pk__in=overrides)}
    if len(selected) != len(overrides):
        raise Problem("invalid_rules", "无效或重复的阈值版本")
    rules.update(selected)
    return policy, sorted(rules.values(), key=lambda r: r.metric_key)


def fetch(snapshot, policy, rules, kind, trace, params, metric_key, preview):
    if not settings.AI_SERVICE_URL:
        return read(snapshot, policy, rules, kind, params, metric_key)
    base = settings.AI_SERVICE_URL + "/internal/v1"
    ids = [str(r.pk) for r in rules]
    query = dict(policy_id=str(policy.pk), threshold_ids=ids)
    if metric_key:
        query["metric_key"] = metric_key
    with httpx.Client(
        timeout=8,
        trust_env=False,
        headers={"X-Trace-Id": trace, "X-Service-Token": settings.AI_SERVICE_TOKEN},
    ) as client:
        url = f"{base}/snapshots/{snapshot.pk}/{kind}"
        if preview:
            res = client.post(
                f"{base}/warning-policies/{policy.pk}/preview",
                json={"snapshot_id": str(snapshot.pk), "threshold_ids": ids},
            )
        elif kind == "scenarios":
            res = client.post(url, params=query, json={"params": params})
        else:
            res = client.get(url, params=query)
        if res.status_code in (401, 403):
            res.raise_for_status()
        if 400 <= res.status_code < 500:
            raise Problem("invalid_analysis_input", "试算或策略输入无效，请核对参数与标尺", 422)
        res.raise_for_status()
        data = Reading.model_validate(res.json()).model_dump()
        if (data["snapshot_id"], data["policy_version"], data["threshold_digest"]) != (
            str(snapshot.pk),
            policy.version,
            rule_digest(rules),
        ):
            raise Problem("version_mismatch", "读模型版本不一致，请重试", 409)
        return data


def reading(snapshot, kind, trace, *, params=None, metric_key=None, policy=None, overrides=()):
    if snapshot.contract_version != "1.0" or snapshot.payload.get("contract_version") != "1.0":
        raise Problem("unsupported_contract", "快照契约版本不支持", 422)
    preview = policy is not None
    policy, rules = configuration(snapshot, policy, overrides)
    td = rule_digest(rules)
    key = f"{kind}:{snapshot.pk}:{policy.pk}:{td}:{digest(metric_key)}"
    persistent = not preview and kind != "scenarios"
    lookup = dict(snapshot=snapshot, policy_version=policy.version, threshold_digest=td)
    locked = False
    if persistent:
        if hit := cache.get(key):
            return hit
        if kind == "warning":
            existing = WarningAssessment.objects.filter(**lookup).first()
            if existing:
                response = dict(existing.response, assessment_id=str(existing.pk))
                cache.set(key, response, CACHE_TTL_SECONDS)
                return response
        locked = cache.add(key + ":lock", 1, LOCK_SECONDS)
        if not locked:
            for _ in range(POLL_ATTEMPTS):
                time.sleep(POLL_INTERVAL_SECONDS)
                if hit := cache.get(key):
                    return hit
    try:
        try:
            data = fetch(snapshot, policy, rules, kind, trace, params, metric_key, preview)
        except (ValueError, KeyError, TypeError) as exc:
            raise Problem("invalid_analysis_input", "快照、策略或试算参数不符合契约", 422) from exc
        except httpx.HTTPError as exc:
            raise Problem(
                "inference_unavailable", "推理服务暂不可用，历史评估与报告仍可读取", 503
            ) from exc
        if kind == "warning" and persistent:
            p = data["plain"]
            a, _ = WarningAssessment.objects.get_or_create(
                **lookup,
                defaults=dict(
                    policy=policy,
                    response=data,
                    max_level=p["max_level"],
                    state=STATES[p["max_level"]],
                    windows={
                        "schema_version": "1.0",
                        "items": p["windows"],
                        "basis": data["technical"]["rules"],
                    },
                    ruler_states=data["technical"]["rulers"],
                    plain_summary=p["plain_summary"],
                ),
            )
            data = dict(a.response, assessment_id=str(a.pk))
        if persistent:
            cache.set(key, data, CACHE_TTL_SECONDS + random.randint(0, CACHE_JITTER_SECONDS))
        return data
    finally:
        if locked:
            cache.delete(key + ":lock")
