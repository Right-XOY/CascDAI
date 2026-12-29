from common.models import Versioned, versions
from django.db import models as m

DRAFT = "示例内容，待专家审核"


class KnowledgeCard(Versioned):
    category = m.CharField(
        max_length=32,
        choices=[
            (k, k)
            for k in ("metric_glossary", "threshold_rationale", "action_plan", "historical_case")
        ],
    )
    code = m.CharField(max_length=80)
    title = m.CharField(max_length=140)
    content = m.TextField(max_length=4000)
    tags = m.JSONField(default=list, blank=True)
    metric_keys = m.JSONField(default=list, blank=True)
    review_status = m.CharField(
        max_length=12, choices=[("draft", "待审核"), ("reviewed", "已审核")], default="draft"
    )
    created_by = m.ForeignKey(
        "auth.User", null=True, on_delete=m.PROTECT, editable=False, related_name="+"
    )

    class Meta:
        db_table = "knowledge_cards"
        constraints = versions("knowledge", "code")
        indexes = [m.Index(fields=["category", "is_active"])]
