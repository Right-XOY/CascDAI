"""Report validation against the seeded historical assessment, without network calls."""

import json
from copy import deepcopy
from secrets import token_urlsafe
from types import SimpleNamespace

import httpx
import jsonschema
import pytest
from apps.disaster.models import WarningAssessment
from apps.disaster.reading import reading
from apps.llm.contract import (
    DRAFT_SCHEMA,
    SCHEMA,
    SYSTEM,
    OutputRejected,
    fallback,
    packet,
    validate_output,
)
from apps.llm.models import LLMInvocation
from apps.llm.services import complete_report, uses_draft
from apps.report.models import InterpretationReport


@pytest.fixture
def evidence(snapshot):
    reading(snapshot, "warning", "regression")
    return packet(WarningAssessment.objects.get(), [])


def explanation(data):
    out = fallback(deepcopy(data))
    out["summary"] = (
        f"本次为历史回放评估（评估标识 {data['references'][0]}），等级 L2，"
        f"策略版本 {data['policy_version']}，评估时间与数据截止时间均为 {data['evaluation_time']}。"
        "包含 13 项标尺指标的状态与 24 小时趋势、条件区间、pi24。历史回放评估结论为警戒。"
    )
    for key, metric in data["metrics"].items():
        out["signals"][key] = (
            f"{metric['plain_name']}（{key}）：当前值为 {metric['current_value']} {metric['unit']}，"
            f"状态为{metric['state_label']}。{metric['plain_meaning']}"
        )
    out["signals"]["h_30d"] += "处于关注、警戒阈值之下且高于紧急阈值；24 小时趋势为下降。"
    out["signals"]["i_src"] += "已达关注阈值、未达警戒阈值。"
    out["signals"]["q_src"] += "该项为相对指标而非发生概率。"
    return out


def test_accept_current_evidence_without_rewriting_it(evidence):
    result = explanation(evidence)
    original = deepcopy(result)
    validate_output(result, evidence, SCHEMA)
    assert result == original
    result["summary"] = "历史回放等级 L2（警戒）。条件区间不等于置信区间。"
    validate_output(result, evidence, SCHEMA)
    result["summary"] = (
        "本次评估处于警戒。相对指标不能解释为事件的发生概率，不代表过程必然发生。"
        "历史回放不等于已预测事件。"
    )
    result["signals"]["i_src"] = "源区失稳信号为静态相对量，不能解释为发生概率。"
    result["signals"]["le_30d"] = "潜热通量相对夏季背景偏高，不代表过程必然发生。"
    validate_output(result, evidence, SCHEMA)


@pytest.mark.parametrize(
    "key,claim",
    [
        ("", "等级 L3"),
        ("", "等级 L2（正常）"),
        ("", "立即发布 L2 预警"),
        ("", "历史回放评估结论为紧急"),
        ("", "预测了事件"),
        ("", "不能解释为发生概率，但预测了事件。"),
        ("", "不代表过程必然发生，但冰崩必然发生。"),
        ("", "并非不能解释为发生概率。"),
        ("", "参考轨必然到达口岸。"),
        ("", "不代表过程必然发生的结论有误。"),
        ("", "立即疏散"),
        ("", "assessment:00000000-0000-0000-0000-000000000000"),
        ("", "2026-08-27T09:00:00+08:00"),
        ("", "评估新增降水 2026 mm"),
        ("h_30d", "状态为紧急"),
        ("h_30d", "状态为正常"),
        ("h_30d", "近 7 天相对夏季背景偏低"),
        ("h_30d", "48 小时趋势为上升"),
        ("h_30d", "当前读数为 30 W/m²"),
        ("h_30d", "当前读数为 24 W/m²"),
        ("i_src", "24 小时趋势为下降"),
        ("q_src", "该项为发生概率"),
        ("q_src", "相对指标而非发生概率。此处给出发生概率。"),
        ("q_src", "给出置信区间"),
    ],
)
def test_do_not_whitelist_measurements_or_invented_assessments(evidence, key, claim):
    out = explanation(evidence)
    if key:
        out["signals"][key] += claim
    else:
        out["summary"] += claim
    with pytest.raises(OutputRejected, match=f"signals.{key}" if key else "summary"):
        validate_output(out, evidence, SCHEMA)


def test_only_complete_exact_default_drafts(evidence):
    template = SimpleNamespace(system_prompt=SYSTEM, output_schema=SCHEMA)
    full = explanation(evidence)
    draft = {k: full[k] for k in DRAFT_SCHEMA["required"]}
    assert complete_report(draft, evidence, template) == full
    partial = {**draft, "warning": "篡改"}
    with pytest.raises(jsonschema.ValidationError):
        validate_output(complete_report(partial, evidence, template), evidence, SCHEMA)
    altered = {**full, "actions": ["篡改"]}
    with pytest.raises(OutputRejected, match="不可修改"):
        validate_output(complete_report(altered, evidence, template), evidence, SCHEMA)
    for custom in (
        SimpleNamespace(system_prompt="自定义模板", output_schema=SCHEMA),
        SimpleNamespace(system_prompt=SYSTEM, output_schema={**SCHEMA, "title": "自定义"}),
    ):
        assert not uses_draft(custom)
        assert complete_report(draft, evidence, custom) == draft
        assert complete_report(full, evidence, custom) == full


def test_summary_retry_uses_safe_feedback_and_preserves_facts(
    settings, api, submit, event, monkeypatch
):
    settings.LLM_BASE_URL = "https://model.invalid"
    settings.LLM_MODEL = "demo"
    settings.LLM_API_KEY = token_urlsafe()
    requests = []

    def post(url, **kwargs):
        system, user = kwargs["json"]["messages"]
        payload = json.loads(user["content"])
        assert payload["schema"] == DRAFT_SCHEMA
        data = payload["evidence"]
        requests.append((system["content"], data))
        full = explanation(data)
        out = {k: full[k] for k in DRAFT_SCHEMA["required"]}
        out["summary"] = (
            "不应记录的原文，过程必然发生。"
            if len(requests) == 1
            else "触发条件未同时满足，不代表过程必然发生。"
        )
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": json.dumps(out)}}]},
        )

    monkeypatch.setattr("apps.llm.services.httpx.post", post)
    result = submit(api(), f"events/{event.pk}/reports")["result"]
    report = InterpretationReport.objects.get(pk=result["report_id"])
    assert report.generated_by == "llm"
    assert len(requests) == 2 and requests[0][1] == requests[1][1]
    reason = "summary 含未通过校验的表述“必然”"
    assert reason not in requests[0][0] and reason in requests[1][0]
    assert "不应记录" not in str(requests) + str(report.sections)
    assert settings.LLM_API_KEY not in str(requests) + str(report.sections)
    for key in ("warning", "actions", "limitations"):
        assert report.sections[key] == requests[0][1][key]
    logs = LLMInvocation.objects.filter(report=report).order_by("created_at")
    assert all(log.request_meta["format"] == "draft" for log in logs)
    assert list(logs.values_list("status", "error_message")) == [
        ("rejected_by_validation", reason),
        ("succeeded", ""),
    ]


@pytest.mark.parametrize("accepted", [True, False])
def test_report_mode_and_redacted_diagnostic(settings, api, submit, event, monkeypatch, accepted):
    settings.LLM_BASE_URL = "https://model.invalid"
    settings.LLM_MODEL = "demo"
    settings.LLM_API_KEY = token_urlsafe()

    def provider(template, data, connection, *, feedback=""):
        out = explanation(data)
        if not accepted:
            out["signals"]["q_src"] += "新增不应记录的内容 999999。"
        return json.dumps(out, ensure_ascii=False), {}

    monkeypatch.setattr("apps.llm.services.call_provider", provider)
    result = submit(api(), f"events/{event.pk}/reports")["result"]
    report = InterpretationReport.objects.get(pk=result["report_id"])
    logs = LLMInvocation.objects.filter(report=report)
    if accepted:
        assert result["generated_by"] == report.generated_by == "llm"
        assert logs.get().status == "succeeded"
        assert "而非发生概率" in report.sections["signals"]["q_src"]
    else:
        assert result["generated_by"] == report.generated_by == "template"
        assert logs.count() == 2
        assert all(log.status == "rejected_by_validation" for log in logs)
        assert all(log.error_message == "signals.q_src 含无依据的数值" for log in logs)
        assert "signals.q_src 含无依据的数值" in report.sections["notice"]
        assert "不应记录" not in str(report.sections)
