import json
import time

import httpx
import jsonschema
from common.api import Problem, digest
from django.conf import settings
from django.db import transaction

from apps.disaster.models import WarningAssessment
from apps.knowledge.models import DRAFT, KnowledgeCard
from apps.report import services as reports

from .contract import SYSTEM, fallback, packet, validate_output
from .models import LLMInvocation, PromptTemplate


def dependencies(assessment):
    template = PromptTemplate.objects.filter(key="report_interpretation", is_active=True).first()
    if not template:
        raise Problem("missing_template", "请先启用报告模板", 409)
    cards = KnowledgeCard.objects.filter(is_active=True).order_by("code")
    keys = set(assessment.ruler_states)
    ids = [
        str(c.pk)
        for c in cards
        if (set(c.metric_keys) & keys or "chain" in c.tags)
        and (
            c.category != "action_plan"
            or any(
                w["active"] and w["code"] in c.code for w in assessment.response["plain"]["windows"]
            )
        )
    ]
    return dict(assessment_id=str(assessment.pk), prompt_id=str(template.pk), card_ids=ids)


def call_provider(template, data):
    response = httpx.post(
        settings.LLM_BASE_URL + "/chat/completions",
        timeout=settings.LLM_TIMEOUT,
        headers={"Authorization": "Bearer " + settings.LLM_API_KEY},
        json={
            "model": settings.LLM_MODEL,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": template.system_prompt
                    if template.system_prompt == SYSTEM
                    else SYSTEM + "\n" + template.system_prompt,
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        dict(evidence=data, schema=template.output_schema), ensure_ascii=False
                    ),
                },
            ],
        },
    )
    response.raise_for_status()
    body = response.json()
    return body["choices"][0]["message"]["content"], body.get("usage") or {}


def generate(job):
    existing = reports.InterpretationReport.objects.filter(pk=job.pk).first()
    if existing:
        return {"report_id": str(existing.pk), "generated_by": existing.generated_by}
    a = WarningAssessment.objects.select_related("snapshot").get(
        pk=job.params["assessment_id"], snapshot_id=job.target_id, snapshot__event=job.event
    )
    template = PromptTemplate.objects.get(pk=job.params["prompt_id"])
    cards = list(KnowledgeCard.objects.filter(pk__in=job.params["card_ids"]).order_by("code"))
    data = packet(a, cards)
    trace = dict(
        input_digest=digest(data), prompt_template_version=f"{template.key}.v{template.version}"
    )
    sections = None
    logs = []
    if settings.LLM_BASE_URL and settings.LLM_MODEL and settings.LLM_API_KEY:
        for attempt in range(2):
            start = time.monotonic()
            usage = {}
            status = "succeeded"
            error = ""
            try:
                raw, usage = call_provider(template, data)
                candidate = json.loads(raw)
                validate_output(candidate, data, template.output_schema)
                sections = candidate
            except (ValueError, TypeError, jsonschema.ValidationError, jsonschema.SchemaError):
                status, error = "rejected_by_validation", "输出未通过结构、引用或事实校验"
            except (httpx.HTTPError, KeyError, IndexError, AttributeError):
                status, error = "failed", "供应商调用失败"

            def tokens(key):
                val = usage.get(key) if isinstance(usage, dict) else None
                return val if type(val) is int and 0 <= val < 2**31 else 0

            logs.append(
                LLMInvocation.objects.create(
                    **trace,
                    provider="openai-compatible",
                    model_name=settings.LLM_MODEL,
                    request_meta={"attempt": attempt + 1, "trace_id": job.trace_id},
                    status=status,
                    error_message=error,
                    latency_ms=int((time.monotonic() - start) * 1000),
                    prompt_tokens=tokens("prompt_tokens"),
                    completion_tokens=tokens("completion_tokens"),
                )
            )
            if sections or status == "failed":
                break
    mode = "llm" if sections else "template"
    sections = sections or fallback(data)
    notices = [a.response["notice"]]
    if mode == "template":
        notices.append("自动降级生成（确定性模板）")
    if any(c.review_status == "draft" for c in cards):
        notices.append(DRAFT)
    sections.update(
        schema_version="1.0",
        notice=" ".join(notices),
        data_until=data["data_until"],
        evaluation_time=data["evaluation_time"],
    )
    with transaction.atomic():
        report = reports.create(
            job,
            a,
            **trace,
            sections=sections,
            generated_by=mode,
            model_name=settings.LLM_MODEL if mode == "llm" else "",
        )
        LLMInvocation.objects.filter(pk__in=[log.pk for log in logs]).update(report=report)
    return {"report_id": str(report.pk), "generated_by": mode}
