"""Personal report credentials. Only the API and report worker receive the wrapping key."""

import json
import re
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from uuid import uuid4

from common.api import Problem
from common.views import Input
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from rest_framework import serializers

from .models import PersonalLLM

PROVIDERS = {
    "openai": "https://api.openai.com/v1",
    "deepseek": "https://api.deepseek.com",
}


def endpoint(provider):
    if provider != "platform":
        return PROVIDERS.get(provider, "")
    url = settings.LLM_BASE_URL
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return ""
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or port == 0
        or parts.query
        or parts.fragment
        or "\\" in url
        or any(c.isspace() for c in url)
    ):
        return ""
    return url


class APIKeyField(serializers.CharField):
    def to_internal_value(self, value):
        if not isinstance(value, str) or not re.fullmatch(r"[!-~]{8,2048}", value):
            raise serializers.ValidationError("API Key 需为 8 至 2048 位可见英文字符，不能包含空格")
        return value


class PersonalModelInput(Input):
    provider = serializers.ChoiceField(
        choices=PersonalLLM.Provider.choices,
        error_messages={"invalid_choice": "请选择支持的服务商"},
    )
    model = serializers.RegexField(
        r"^[A-Za-z0-9][A-Za-z0-9._:/-]*\Z",
        max_length=160,
        error_messages={"invalid": "请填写有效的模型名"},
    )
    api_key = APIKeyField(write_only=True, required=False)

    def validate(self, data):
        if data["model"] == data.get("api_key") or data["model"].startswith("sk-"):
            raise serializers.ValidationError("请勿将 API Key 填入模型名")
        return data

    def validate_provider(self, value):
        if not endpoint(value):
            raise serializers.ValidationError("平台尚未配置可用的 HTTPS 模型服务")
        return value


def unlock(record):
    # Bind the secret to its owner and exact destination, including the configured API path.
    try:
        data = Fernet(settings.LLM_CREDENTIAL_KEY).decrypt(record.encrypted_key.encode())
        owner, provider, url, key = json.loads(data)
    except (InvalidToken, ValueError, TypeError):
        return None
    if (owner, provider, url) != (record.user_id, record.provider, endpoint(record.provider)):
        return None
    return key


def personal_status(user):
    record = PersonalLLM.objects.filter(user=user).first()
    platform = endpoint("platform")
    return {
        "platform_host": urlsplit(platform).netloc if platform else "",
        "platform_model": settings.LLM_MODEL if platform else "",
        "personal": {
            "provider": record.provider,
            "model": record.model_name,
            "needs_key": not bool(unlock(record)),
        }
        if record
        else None,
    }


def update_personal(user, data):
    if data is None:
        PersonalLLM.objects.filter(user=user).delete()
        return "removed"
    record = PersonalLLM.objects.filter(user=user).first()
    provider = data["provider"]
    if "api_key" in data:
        if not settings.LLM_CREDENTIAL_KEY:
            raise Problem("key_unavailable", "个人密钥存储暂不可用", 503)
        payload = json.dumps([user.pk, provider, endpoint(provider), data["api_key"]])
        encrypted = Fernet(settings.LLM_CREDENTIAL_KEY).encrypt(payload.encode()).decode("ascii")
    elif record and provider == record.provider and unlock(record):
        encrypted = record.encrypted_key
    else:
        raise Problem("key_required", "请为所选服务填写新的 API Key")
    PersonalLLM.objects.update_or_create(
        user=user,
        defaults={
            "provider": provider,
            "model_name": data["model"],
            "encrypted_key": encrypted,
            "revision": uuid4(),
        },
    )
    return "saved" if "api_key" in data else "model_changed"


@dataclass(frozen=True)
class Connection:
    provider: str
    base_url: str
    model: str
    key: str = field(repr=False)


def report_connection(job):
    revision = job.params.get("llm_revision")
    if revision:
        record = PersonalLLM.objects.filter(
            user_id=job.created_by_id, user__is_active=True, revision=revision
        ).first()
        if record and (key := unlock(record)):
            return Connection(record.provider, endpoint(record.provider), record.model_name, key)
        # Changed or deleted while queued. Never charge a different key for this job.
        return None
    if settings.LLM_BASE_URL and settings.LLM_MODEL and settings.LLM_API_KEY:
        return Connection(
            "openai-compatible", settings.LLM_BASE_URL, settings.LLM_MODEL, settings.LLM_API_KEY
        )
    return None
