from uuid import uuid4

from common.models import Fact, Versioned, versions
from django.db import models as m


class PersonalLLM(m.Model):
    class Provider(m.TextChoices):
        OPENAI = "openai", "OpenAI"
        DEEPSEEK = "deepseek", "DeepSeek"
        PLATFORM = "platform", "平台服务"

    user = m.OneToOneField("auth.User", primary_key=True, on_delete=m.CASCADE)
    provider = m.CharField(max_length=16, choices=Provider.choices)
    model_name = m.CharField(max_length=160)
    encrypted_key = m.TextField(editable=False)
    revision = m.UUIDField(default=uuid4, editable=False)

    class Meta:
        db_table = "personal_llm_settings"


class PromptTemplate(Versioned):
    key = m.CharField(max_length=64)
    description = m.CharField(max_length=200, blank=True)
    system_prompt = m.TextField()
    output_schema = m.JSONField()
    created_by = m.ForeignKey(
        "auth.User", null=True, on_delete=m.PROTECT, editable=False, related_name="+"
    )

    class Meta:
        db_table = "prompt_templates"
        constraints = versions("prompt", "key")


class LLMInvocation(Fact):
    report = m.ForeignKey("report.InterpretationReport", null=True, on_delete=m.PROTECT)
    provider = m.CharField(max_length=80)
    model_name = m.CharField(max_length=160)
    prompt_template_version = m.CharField(max_length=96)
    input_digest = m.CharField(max_length=64)
    request_meta = m.JSONField(default=dict)
    response_meta = m.JSONField(default=dict)
    prompt_tokens = m.PositiveIntegerField(default=0)
    completion_tokens = m.PositiveIntegerField(default=0)
    latency_ms = m.PositiveIntegerField()
    status = m.CharField(max_length=32)
    error_message = m.TextField(blank=True)

    class Meta:
        db_table = "llm_invocations"
        indexes = [m.Index(fields=["-created_at"])]
