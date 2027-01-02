import json
from secrets import token_urlsafe

import httpx
import pytest
from apps.audit.models import AuditLog
from apps.disaster.models import BatchJob
from apps.llm.contract import fallback
from apps.llm.models import LLMInvocation, PersonalLLM
from apps.llm.personal import report_connection, unlock
from apps.report.models import InterpretationReport
from cryptography.fernet import Fernet
from rest_framework.test import APIClient

ME = "/api/v1/users/me"


def change(client, version, **fields):
    return client.patch(ME, fields, format="json", HTTP_IF_MATCH=str(version))


def test_personal_profile(api):
    assert APIClient().get(ME).status_code == 401
    client = api()
    before = client.get(ME).json()
    v = before["version"]
    assert before["llm"]["personal"] is None
    assert client.patch(ME, {"org": "其他"}, format="json").status_code == 409
    for invalid in (
        {"username": "other"},
        {"role": "admin"},
        {"is_active": False},
        {"id": 42},
        {"password": token_urlsafe()},
        {"org": "x" * 129},
        {},
    ):
        assert change(client, v, **invalid).status_code == 400
    response = change(client, v, display_name=" 林晓 ", org="应急中心")
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    assert response.json()["version"] == v + 1
    assert change(client, v, org="过期").status_code == 409
    after = client.get(ME).json()
    assert (after["display_name"], after["org"]) == ("林晓", "应急中心")
    assert after["role"] == before["role"]
    assert change(client, v + 1, display_name="", org="").json()["display_name"] == ""


def test_credential_lifecycle(api):
    client = api("expert")
    secret = token_urlsafe()
    v = client.get(ME).json()["version"]
    model = {"provider": "openai", "model": "model-v1"}
    response = change(client, v, llm={**model, "api_key": secret})
    assert response.status_code == 200
    record = PersonalLLM.objects.get()
    assert secret not in record.encrypted_key and unlock(record) == secret
    assert response.json()["llm"]["personal"] == {**model, "needs_key": False}
    assert api().get(ME).json()["llm"]["personal"] is None
    assert change(api(), 1, llm=model).status_code == 400
    public = [
        response.content,
        client.get(ME).content,
        api("admin").get("/api/v1/users").content,
        str(list(AuditLog.objects.values())).encode(),
    ]
    assert all(
        secret.encode() not in item and record.encrypted_key.encode() not in item for item in public
    )
    assert change(client, v + 1, llm={**model, "model": "org/model:latest"}).status_code == 200
    updated = PersonalLLM.objects.get()
    assert updated.revision != record.revision and updated.encrypted_key == record.encrypted_key
    model["provider"] = "deepseek"
    assert change(client, v + 2, llm=model, org="未保存").status_code == 400
    assert client.get(ME).json()["org"] != "未保存"
    replacement = token_urlsafe()
    assert change(client, v + 2, llm={**model, "api_key": replacement}).status_code == 200
    assert unlock(PersonalLLM.objects.get()) == replacement
    assert change(client, v + 2, llm=None).status_code == 409
    assert change(client, v + 3, llm=None).json()["llm"]["personal"] is None
    assert not PersonalLLM.objects.exists()


def test_reject_invalid_settings(api, settings):
    client = api("admin")
    v = client.get(ME).json()["version"]
    secret = token_urlsafe()
    defaults = dict(provider="openai", model="test", api_key=secret)
    for patch in (
        {"api_key": "bad key!"},
        {"api_key": 123456789},
        {"api_key": "a" * 2049},
        {"base_url": "https://example.org"},
        {"provider": "other"},
        {"provider": "platform"},
        {"model": secret},
        {"model": ""},
        {"model": "bad model"},
        {"model": "x" * 161},
    ):
        response = change(client, v, llm={**defaults, **patch})
        assert response.status_code == 400 and secret.encode() not in response.content
    for url in (
        "http://service.invalid",
        "https://user:pass@service.invalid",
        "https://[",
        "https://service.invalid/?token=x",
    ):
        settings.LLM_BASE_URL = url
        assert client.get(ME).json()["llm"]["platform_host"] == ""
        assert change(client, v, llm={**defaults, "provider": "platform"}).status_code == 400
    assert not PersonalLLM.objects.exists()


@pytest.mark.parametrize(
    "provider,url",
    [
        ("platform", "https://llm.example.org/v1"),
        ("openai", "https://api.openai.com/v1"),
        ("deepseek", "https://api.deepseek.com"),
    ],
)
def test_report_uses_submitters_credential(
    api, event, submit, monkeypatch, settings, provider, url
):
    settings.LLM_BASE_URL = "https://llm.example.org/v1"
    settings.LLM_API_KEY = token_urlsafe()
    settings.LLM_MODEL = "platform-default"
    client = api()
    user = client.get(ME).json()
    assert user["llm"]["platform_host"] == "llm.example.org"
    secret = token_urlsafe()
    data = {"provider": provider, "model": "my-model", "api_key": secret}
    assert change(client, user["version"], llm=data).status_code == 200
    requests = []

    def post(target, **kwargs):
        assert not kwargs["follow_redirects"]
        body = kwargs["json"]
        requests.append((target, kwargs["headers"]["Authorization"], body["model"]))
        assert secret not in json.dumps(body)
        evidence = json.loads(body["messages"][1]["content"])["evidence"]
        output = fallback(evidence)
        output["summary"] = "历史回放"
        output["signals"] = {k: "相对背景变化" for k in evidence["metrics"]}
        return httpx.Response(
            200,
            request=httpx.Request("POST", target),
            json={"choices": [{"message": {"content": json.dumps(output)}}]},
        )

    monkeypatch.setattr("apps.llm.services.httpx.post", post)
    for actor in (client, api("expert")):
        status = submit(actor, f"events/{event.pk}/reports")
        assert status["result"]["generated_by"] == "llm"
    assert requests == [
        (url + "/chat/completions", "Bearer " + secret, "my-model"),
        (
            settings.LLM_BASE_URL + "/chat/completions",
            "Bearer " + settings.LLM_API_KEY,
            settings.LLM_MODEL,
        ),
    ]
    job = BatchJob.objects.get(job_type="llm_report", created_by_id=user["id"])
    assert report_connection(job).provider == provider
    assert secret not in repr(report_connection(job))
    for table in (AuditLog, BatchJob, LLMInvocation, InterpretationReport):
        assert secret not in str(list(table.objects.values()))
    assert (
        change(client, user["version"] + 1, llm={**data, "api_key": token_urlsafe()}).status_code
        == 200
    )
    assert report_connection(job) is None
    assert change(client, user["version"] + 2, llm=None).status_code == 200
    assert report_connection(job) is None


def test_invalidated_personal_key_never_uses_another_destination(
    api, event, submit, settings, monkeypatch
):
    settings.LLM_BASE_URL = "https://original.invalid/v1"
    settings.LLM_API_KEY = token_urlsafe()
    settings.LLM_MODEL = "platform-default"
    client = api()
    v = client.get(ME).json()["version"]
    data = dict(provider="platform", model="test-model", api_key=token_urlsafe())
    assert change(client, v, llm=data).status_code == 200
    settings.LLM_BASE_URL = "https://changed.invalid/v1"
    assert client.get(ME).json()["llm"]["personal"]["needs_key"]
    assert change(client, v + 1, llm=dict(provider="platform", model="test")).status_code == 400
    monkeypatch.setattr(
        "apps.llm.services.httpx.post", lambda *a, **k: pytest.fail("Unexpected external call")
    )
    assert submit(client, f"events/{event.pk}/reports")["result"]["generated_by"] == "template"
    settings.LLM_BASE_URL = "https://original.invalid/v1"
    settings.LLM_CREDENTIAL_KEY = Fernet.generate_key().decode()
    assert client.get(ME).json()["llm"]["personal"]["needs_key"]
    assert change(client, v + 1, llm=None).status_code == 200
