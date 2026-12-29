from uuid import uuid4

from django.core.exceptions import ValidationError
from django.db import models


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Fact(Record):
    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValidationError("历史事实不可修改")
        kwargs["force_insert"] = True
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("历史事实不可删除")

    class Meta:
        abstract = True


class Versioned(Record):
    version = models.PositiveIntegerField(default=1, editable=False)
    is_active = models.BooleanField(default=False, editable=False)
    updated_by = models.ForeignKey("auth.User", on_delete=models.PROTECT, null=True, editable=False)

    class Meta:
        abstract = True


def versions(prefix, *keys):
    return [
        models.UniqueConstraint(fields=[*keys, "version"], name=prefix + "_unique_version"),
        models.UniqueConstraint(
            fields=keys, condition=models.Q(is_active=True), name=prefix + "_one_active"
        ),
    ]
