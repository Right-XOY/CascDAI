from common.models import Fact
from django.db import models


class AuditLog(Fact):
    actor = models.ForeignKey("auth.User", null=True, on_delete=models.PROTECT)
    action = models.CharField(max_length=100)
    resource_type = models.CharField(max_length=80)
    resource_id = models.CharField(max_length=100)
    detail = models.JSONField(default=dict)

    class Meta:
        db_table = "audit_logs"
        indexes = [
            models.Index(fields=["resource_type", "resource_id"]),
            models.Index(fields=["-created_at"]),
        ]


def audit(actor, action, obj, **detail):
    return AuditLog.objects.create(
        actor=actor,
        action=action,
        resource_type=obj._meta.model_name,
        resource_id=str(obj.pk),
        detail=detail,
    )
