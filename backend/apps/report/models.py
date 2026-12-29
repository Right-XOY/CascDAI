from common.models import Fact
from django.db import models as m
from django.utils import timezone


class InterpretationReport(Fact):
    event = m.ForeignKey("disaster.DisasterEvent", on_delete=m.PROTECT)
    snapshot = m.ForeignKey("disaster.AnalysisSnapshot", on_delete=m.PROTECT)
    warning_assessment = m.ForeignKey("disaster.WarningAssessment", on_delete=m.PROTECT)
    title = m.CharField(max_length=256)
    status = m.CharField(max_length=20, default="ready", db_index=True)
    sections = m.JSONField()
    model_name = m.CharField(max_length=160, blank=True)
    prompt_template_version = m.CharField(max_length=96)
    generated_by = m.CharField(max_length=12)
    input_digest = m.CharField(max_length=64)
    error_message = m.TextField(blank=True)
    created_by = m.ForeignKey("auth.User", null=True, on_delete=m.PROTECT)
    completed_at = m.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "interpretation_reports"
        indexes = [m.Index(fields=["event", "-created_at"])]
