from casc_ai.rules import validate_policy, validate_rule
from common.views import ADMIN, EXPERT, Browse, Input, VersionedView, checked, serializer_for
from django.shortcuts import get_object_or_404
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import AuditLog
from apps.knowledge.models import DRAFT, KnowledgeCard
from apps.llm.models import LLMInvocation, PromptTemplate

from .models import AnalysisSnapshot, ThresholdRule, WarningPolicy
from .reading import reading


class Thresholds(VersionedView):
    queryset = ThresholdRule.objects.order_by("metric_key", "-version")
    scope = ("event_type", "metric_key")
    filters = (*scope, "is_active")
    validate_obj = staticmethod(validate_rule)


class PreviewInput(Input):
    snapshot_id = serializers.UUIDField()
    threshold_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list, max_length=100
    )


class Policies(VersionedView):
    queryset = WarningPolicy.objects.order_by("-version")
    scope = ("event_type",)
    filters = (*scope, "is_active")

    def validate_obj(self, obj):
        validate_policy(obj)
        keys = set(
            ThresholdRule.objects.filter(event_type=obj.event_type, is_active=True).values_list(
                "metric_key", flat=True
            )
        )

        def check_metrics(node):
            if node.get("type") == "ruler_state_at_least" and node["metric_key"] not in keys:
                raise ValueError("标尺尚未配置")
            if "condition" in node:
                check_metrics(node["condition"])
            for child in node.get("conditions", []):
                check_metrics(child)

        for level in obj.levels:
            check_metrics(level["condition"])

    @action(methods=["post"], detail=True, write_roles=EXPERT)
    def preview(self, request, pk=None):
        inp = checked(PreviewInput, request.data)
        snapshot = get_object_or_404(AnalysisSnapshot, pk=inp["snapshot_id"], status="succeeded")
        return Response(
            reading(
                snapshot,
                "warning",
                request.trace_id,
                policy=self.get_object(),
                overrides=inp["threshold_ids"],
            )
        )


class TemplateSerializer(serializer_for(PromptTemplate)):
    system_prompt = serializers.CharField(max_length=16_000)


class Templates(VersionedView):
    serializer_class = TemplateSerializer
    queryset = PromptTemplate.objects.order_by("-version")
    roles = ADMIN
    scope = ("key",)
    filters = (*scope, "is_active")

    def validate_obj(self, obj):
        import json

        import jsonschema

        schema = obj.output_schema
        if (
            not isinstance(schema, dict)
            or "$ref" in json.dumps(schema)
            or "$dynamicRef" in json.dumps(schema)
        ):
            raise ValueError("仅支持本地内联契约")
        try:
            jsonschema.Draft202012Validator.check_schema(schema)
        except jsonschema.SchemaError as exc:
            raise ValueError("无效契约") from exc


class CardSerializer(serializer_for(KnowledgeCard)):
    notice = serializers.SerializerMethodField()
    tags = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False, max_length=64
    )
    metric_keys = serializers.ListField(
        child=serializers.CharField(max_length=80), required=False, max_length=64
    )

    def get_notice(self, obj):
        return DRAFT if obj.review_status == "draft" else ""


class Cards(VersionedView):
    queryset = KnowledgeCard.objects.order_by("code", "-version")
    scope = ("code",)
    filters = (*scope, "category", "is_active", "review_status")
    serializer_class = CardSerializer
    write_roles = EXPERT
    auto_activate = True

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "list":
            key = self.request.query_params.get("metric_key")
            if key:
                qs = qs.filter(pk__in=[r.pk for r in qs if key in r.metric_keys])
        return qs


class Audit(Browse):
    roles = ADMIN
    queryset = AuditLog.objects.order_by("-created_at")
    filters = ("resource_id", "action")


class Invocations(Browse):
    roles = ADMIN
    queryset = LLMInvocation.objects.order_by("-created_at")
    filters = ("report_id", "status")
