from apps.audit.models import audit
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import mixins, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from .api import Problem, digest

ADMIN = ("admin",)
EXPERT = ("admin", "expert")
ALL = (*EXPERT, "field_officer")


def checked(serializer, data):
    obj = serializer(data=data)
    obj.is_valid(raise_exception=True)
    return obj.validated_data


class StrictFields:
    def to_internal_value(self, data):
        writable = {k for k, field in self.fields.items() if not field.read_only}
        if not isinstance(data, dict) or set(data) - writable:
            raise serializers.ValidationError({"non_field_errors": ["请求含未知字段或格式错误"]})
        return super().to_internal_value(data)


class Input(StrictFields, serializers.Serializer):
    pass


class VersionInput(Input):
    expected_version = serializers.IntegerField(required=False, min_value=0)


def writable_data(request):
    # Optimistic concurrency metadata is consumed by expected(), never by the model.
    data = request.data
    if isinstance(data, dict) and "expected_version" in data:
        data = data.copy()
        checked(VersionInput, {"expected_version": data.pop("expected_version")})
    return data


def expected(request, version):
    raw = request.headers.get(
        "If-Match", request.data.get("expected_version") if isinstance(request.data, dict) else None
    )
    if str(raw).strip('"') != str(version) or (
        isinstance(request.data, dict)
        and str(request.data.get("expected_version", version)) != str(version)
    ):
        raise Problem("version_conflict", "请提交正确的 expected_version 或 If-Match", 409)


def serializer_for(model, exclude=()):
    class Auto(StrictFields, serializers.ModelSerializer):
        class Meta:
            pass

    Auto.Meta.model = model
    Auto.Meta.exclude = exclude
    Auto.Meta.validators = []
    Auto.__name__ = model.__name__ + "Serializer"
    return Auto


class Browse(viewsets.ReadOnlyModelViewSet):
    lookup_value_regex = "[0-9a-fA-F-]{36}"
    filters = ()
    write_roles = ADMIN
    roles = ALL

    def get_queryset(self):
        qs = super().get_queryset()
        query = self.request.query_params
        if self.action == "list":
            for k in self.filters:
                if k in query:
                    value = query[k]
                    if k == "is_active":
                        if value.lower() not in ("true", "false"):
                            raise Problem("invalid_filter", "需要布尔值")
                        value = value.lower() == "true"
                    qs = qs.filter(**{k: value})
        return qs

    def get_serializer_class(self):
        return self.serializer_class or serializer_for(self.queryset.model)


class Managed(mixins.CreateModelMixin, mixins.UpdateModelMixin, Browse):
    def perform_create(self, serializer):
        obj = serializer.save()
        audit(self.request.user, "create", obj, fields=list(serializer.validated_data))

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, pk=None, **kwargs):
        obj = get_object_or_404(self.get_queryset().select_for_update(), pk=pk)
        expected(request, obj.version)
        serializer = self.get_serializer(
            obj, data=writable_data(request), partial=kwargs.get("partial", False)
        )
        serializer.is_valid(raise_exception=True)
        fields = list(serializer.validated_data)
        before = digest({k: getattr(obj, k) for k in fields})
        obj = serializer.save(version=obj.version + 1)
        audit(
            request.user,
            "update",
            obj,
            fields=fields,
            before=before,
            after=digest({k: getattr(obj, k) for k in fields}),
        )
        return Response(serializer.data)


class VersionedView(Managed):
    scope = ()
    auto_activate = False

    def validate_obj(self, obj):
        pass

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=writable_data(request))
        serializer.is_valid(raise_exception=True)
        return self.revise(request, serializer.validated_data)

    @transaction.atomic
    def update(self, request, pk=None, **kwargs):
        obj = self.get_object()
        serializer = self.get_serializer(obj, data=writable_data(request), partial=True)
        serializer.is_valid(raise_exception=True)
        data = {f.name: getattr(obj, f.name) for f in obj._meta.fields if f.editable}
        data.update(serializer.validated_data)
        if any(data[k] != getattr(obj, k) for k in self.scope):
            raise Problem("scope_locked", "版本归属不可更改")
        return self.revise(request, data, obj)

    def revise(self, request, data, base=None):
        qs = self.queryset.model.objects.filter(**{k: data[k] for k in self.scope})
        latest = qs.select_for_update().order_by("-version").first()
        if latest:
            expected(request, latest.version)
            if base and latest.pk != base.pk:
                raise Problem("version_conflict", "请基于最新版本修改", 409)
        new = self.queryset.model(
            **data,
            version=latest.version + 1 if latest else 1,
            updated_by=request.user,
            is_active=self.auto_activate,
        )
        if hasattr(new, "created_by"):
            new.created_by = request.user
        try:
            self.validate_obj(new)
        except (TypeError, ValueError, KeyError) as exc:
            raise Problem("invalid_config", "配置格式或条件不合法", 422) from exc
        if self.auto_activate:
            qs.filter(is_active=True).update(is_active=False)
        new.save(force_insert=True)
        audit(
            request.user,
            "revise",
            new,
            version=new.version,
            previous=str(latest.pk) if latest else None,
            after=digest(data),
        )
        return Response(self.get_serializer(new).data, status=201)

    @action(methods=["post"], detail=True)
    @transaction.atomic
    def activate(self, request, pk=None):
        checked(VersionInput, request.data)
        obj = self.get_object()
        qs = self.queryset.model.objects.filter(**{k: getattr(obj, k) for k in self.scope})
        versions = list(qs.select_for_update().order_by("version"))
        old = next((v for v in versions if v.is_active), None)
        expected(request, old.version if old else 0)
        qs.filter(is_active=True).update(is_active=False)
        qs.filter(pk=obj.pk).update(is_active=True)
        audit(request.user, "activate", obj, before=old.version if old else 0, after=obj.version)
        obj.refresh_from_db()
        return Response(self.get_serializer(obj).data)
