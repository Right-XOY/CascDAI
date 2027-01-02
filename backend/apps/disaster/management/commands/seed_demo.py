import csv
import os
from getpass import getpass

from casc_ai.rules import STATES
from casc_data.registry import CASE, EVENT_TIME, LOCATION, PORT
from django.conf import settings
from django.contrib.auth.models import User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import UserProfile
from apps.disaster.models import DataSource, DisasterEvent, Region, ThresholdRule, WarningPolicy
from apps.disaster.publication import SOURCE, analyze, ingest
from apps.knowledge.models import KnowledgeCard
from apps.llm.contract import SCHEMA, SYSTEM
from apps.llm.models import PromptTemplate


def defaults(snap):
    import numpy as np
    from pandas import read_csv

    path = settings.DATA_ROOT / CASE
    df = read_csv(path / "windows.csv").iloc[:-14]
    modules = snap.payload["modules"]
    metrics = modules["trigger"]["metrics"]
    with (path / "q3_summary.csv").open(encoding="utf-8") as f:
        q = {r["item"]: r["value"] for r in csv.DictReader(f)}
    for k, name, unit in [
        ("api_30d", "前期蓄水信号", "mm"),
        ("pdd_7d", "融雪信号", "℃·d"),
        ("i_src", "源区失稳信号", ""),
        ("q_src", "冰崩链软风险", ""),
    ]:
        v = metrics[k]["threshold"]
        limits = [0.9 * v, v, min(1, v * 1.1) if k == "i_src" else v * 1.1]
        if k == "q_src":
            limits = [float(q["q_bg_p" + n]) for n in ("90", "95", "99")]
        yield k, name, unit, limits, "竞赛标定，分档供演示。", "应与其他条件联合研判。"
    for item in modules["signals"]["items"]:
        column = next(
            col for col in df.columns[1:] if col.lower().replace("/", "_") + "d" == item["key"]
        )
        levels = [0.8, 0.9, 0.975] if item["direction"] == "偏高" else [0.2, 0.1, 0.025]
        yield (
            item["key"],
            item["plain_name"],
            item["unit"],
            list(np.nanquantile(df[column], levels)),
            "夏季背景分位分档，供演示。",
            item["plain_meaning"],
        )


def configuration(snap, user):
    def card(code, title, content, category, keys, reviewed=True):
        KnowledgeCard.objects.get_or_create(
            code=code,
            version=1,
            defaults=dict(
                title=title,
                content=content,
                category=category,
                metric_keys=keys,
                tags=["chain"],
                review_status="reviewed" if reviewed else "draft",
                is_active=True,
                created_by=user,
                updated_by=user,
            ),
        )

    for k, name, unit, values, basis, meaning in defaults(snap):
        bands = [
            dict(state=s, label=label, value=v)
            for s, label, v in zip(
                STATES,
                ["正常", "关注", "警戒", "紧急"],
                [None, *values],
            )
        ]
        ThresholdRule.objects.get_or_create(
            event_type="chain",
            metric_key=k,
            version=1,
            defaults=dict(
                display_name=name,
                plain_name=name,
                unit=unit,
                direction="higher_worse" if values[0] < values[1] else "lower_worse",
                bands=bands,
                thresholds=[
                    dict(key=b["state"], label=b["label"], value=b["value"], meaning=basis)
                    for b in bands[1:]
                ],
                plain_meaning_template=meaning,
                is_active=True,
                updated_by=user,
            ),
        )
        card("glossary." + k, name, meaning, "metric_glossary", [k])
    card(
        "threshold.melt",
        "融水条件",
        "前期蓄水和融雪须同时达到标定值。单项越限不能视为触发。",
        "threshold_rationale",
        ["api_30d", "pdd_7d"],
    )
    card(
        "history.gyirong",
        "吉隆回放",
        "参考轨未达口岸，条件区间过宽，模型时间分辨力有限。",
        "historical_case",
        [],
    )
    conditions = [
        {
            "op": "any_of",
            "conditions": [
                {"type": "ruler_state_at_least", "metric_key": k, "state": "watch"}
                for k in ("api_30d", "pdd_7d", "precip_30d", "q_src")
            ]
            + [{"type": "soft_risk_at_least", "metric_key": "percentile", "threshold": 0.9}],
        },
        {
            "op": "any_of",
            "conditions": [
                {"type": "trigger_branch_met", "branch_key": "hard"},
                {"type": "forecast_probability_within", "horizon_h": 24, "threshold": 0.2},
            ],
        },
        {"type": "simulation_reach_confirmed", "target": "port"},
    ]
    levels = []
    for i, (label, action, owner) in enumerate(
        [
            ("关注", "加密监测并核实数据", "值班员"),
            ("警戒", "核对预案并通知责任人", "值班负责人"),
            ("紧急", "按批准预案组织疏散和上报", "现场指挥"),
        ]
    ):
        code = f"L{i + 1}"
        card("action." + code, label, action, "action_plan", [], False)
        levels.append(
            dict(
                code=code,
                label=label,
                rule_id="chain." + code,
                condition=conditions[i],
                review_status="draft",
                actions=[dict(text=action, priority=1, owner_hint=owner)],
            )
        )
    WarningPolicy.objects.get_or_create(
        event_type="chain",
        version=1,
        defaults=dict(
            name="吉隆历史复盘（演示）",
            levels=levels,
            window_rules=dict(validity_h=120, preparation_h=2, margin_min=10),
            is_active=True,
            updated_by=user,
        ),
    )
    PromptTemplate.objects.get_or_create(
        key="report_interpretation",
        version=1,
        defaults=dict(
            system_prompt=SYSTEM,
            output_schema=SCHEMA,
            is_active=True,
            created_by=user,
            updated_by=user,
        ),
    )


class Command(BaseCommand):
    help = "登记论文数据并发布吉隆历史回放，不覆盖已修改的配置和账户"

    def add_arguments(self, parser):
        parser.add_argument("--admin-only", action="store_true", help="仅初始化管理员和案例数据")

    def handle(self, *args, admin_only=False, **kwargs):
        with transaction.atomic():
            for name, role, title in [
                ("admin", "admin", "管理员"),
                ("expert", "expert", "专家"),
                ("officer", "field_officer", "一线值班员"),
            ]:
                if admin_only and name != "admin":
                    continue
                user, created = User.objects.get_or_create(username=name)
                if created:
                    pwd = os.getenv(f"SEED_{name.upper()}_PASSWORD")
                    if admin_only and not pwd:
                        pwd = getpass("请为 admin 设置独立密码（16 至 128 位） ")
                        if pwd != getpass("请再次输入密码 "):
                            raise CommandError("两次密码不一致")
                    minimum = 16 if admin_only else 10
                    if not pwd or not minimum <= len(pwd) <= 128:
                        raise CommandError(
                            f"请设置 {minimum} 至 128 位的 SEED_{name.upper()}_PASSWORD"
                        )
                    user.set_password(pwd)
                    user.save()
                UserProfile.objects.get_or_create(
                    user=user, defaults=dict(role=role, display_name=title)
                )
            admin = User.objects.get(username="admin")
            region, _ = Region.objects.get_or_create(code="GYIRONG", defaults=dict(name="吉隆流域"))
            event, _ = DisasterEvent.objects.get_or_create(
                pk="7e32bda1-fbe3-4cef-9f49-a4d96430a826",
                defaults=dict(
                    region=region,
                    name="吉隆口岸 2026-08-26 链式灾害",
                    event_time=EVENT_TIME,
                    location=LOCATION,
                    gully_location=PORT,
                    status="active",
                    chain_stages=["冰崩", "碎屑流", "泥石流", "山洪"],
                ),
            )
            event.refresh_from_db()
            source, _ = DataSource.objects.get_or_create(
                name=SOURCE,
                defaults=dict(source_type="processed", provider="MathorCup", config={"case": CASE}),
            )
            ids = ingest(event, source.pk)
            snap = analyze(event, admin, sorted(ids))
            configuration(snap, admin)
        self.stdout.write(f"event={event.pk} snapshot={snap.pk} v{snap.version}")
