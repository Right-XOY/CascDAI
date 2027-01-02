from casc_ai.schema import Point, Scenario
from casc_data.registry import CASE
from common.api import Problem
from common.views import (
    ALL,
    EXPERT,
    Browse,
    Input,
    Managed,
    VersionInput,
    checked,
    expected,
    serializer_for,
)
from django.conf import settings
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.audit.models import audit
from apps.llm.services import dependencies
from apps.report.models import InterpretationReport

from .contracts import validate_snapshot
from .jobs import enqueue
from .models import (
    AnalysisSnapshot,
    BatchJob,
    Dataset,
    DataSource,
    DisasterEvent,
    Region,
    SnapshotArtifact,
    WarningAssessment,
)
from .publication import SOURCE, ensure_case, latest_inputs
from .reading import reading

MAX_POLYGONS = 64
MAX_RINGS = 256
MAX_POINTS = 10_000


class RegionSerializer(serializer_for(Region)):
    def validate_boundary(self, value):
        if value is None:
            return None
        if (
            not isinstance(value, dict)
            or set(value) != {"type", "coordinates"}
            or value["type"] != "MultiPolygon"
        ):
            raise serializers.ValidationError("需要 GeoJSON MultiPolygon")
        polygons = value["coordinates"]
        if not isinstance(polygons, list) or not 1 <= len(polygons) <= MAX_POLYGONS:
            raise serializers.ValidationError(f"多边形数量须在 1 到 {MAX_POLYGONS} 之间")
        rings = points = 0
        try:
            for poly in polygons:
                if not isinstance(poly, list) or not poly:
                    raise ValueError
                rings += len(poly)
                if rings > MAX_RINGS:
                    raise ValueError
                for ring in poly:
                    if not isinstance(ring, list) or len(ring) < 4:
                        raise ValueError
                    points += len(ring)
                    if points > MAX_POINTS or ring[0] != ring[-1]:
                        raise ValueError
                    for pair in ring:
                        if not isinstance(pair, list) or len(pair) != 2:
                            raise ValueError
                        Point.model_validate({"lon": pair[0], "lat": pair[1]}, strict=True)
        except (TypeError, KeyError, ValueError) as exc:
            raise serializers.ValidationError(
                f"无效多边形，最多 {MAX_RINGS} 个环、{MAX_POINTS} 个坐标点"
            ) from exc
        return value


class Regions(Managed):
    queryset = Region.objects.order_by("code")
    serializer_class = RegionSerializer


class SourceSerializer(serializer_for(DataSource)):
    def validate_config(self, data):
        if data not in ({}, {"case": CASE}):
            raise serializers.ValidationError("仅支持内置数据目录引用")
        return data


class Sources(Managed):
    queryset = DataSource.objects.order_by("name")
    serializer_class = SourceSerializer


class Datasets(Browse):
    queryset = Dataset.objects.order_by("-created_at")
    filters = ("event_id", "source_id", "category", "status")
    serializer_class = serializer_for(Dataset, ("storage_uri",))


class EventSerializer(serializer_for(DisasterEvent)):
    chain_stages = serializers.ListField(
        child=serializers.CharField(max_length=64), required=False, max_length=32
    )
    description = serializers.CharField(required=False, allow_blank=True, max_length=4000)

    def validate_location(self, obj):
        try:
            return Point.model_validate(obj).model_dump()
        except ValueError as exc:
            raise serializers.ValidationError("请提供合法经纬度 lon、lat") from exc

    def validate_gully_location(self, obj):
        return self.validate_location(obj) if obj is not None else None

    def validate(self, data):
        if (
            self.instance
            and self.instance.snapshots.exists()
            and any(
                k in data and data[k] != getattr(self.instance, k)
                for k in ("location", "gully_location", "event_time", "disaster_type")
            )
        ):
            raise serializers.ValidationError("已有快照，不能更改时空归属")
        return data


class IngestInput(Input):
    source_id = serializers.UUIDField(required=False)


class AnalyzeInput(Input):
    dataset_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, min_length=1, max_length=100
    )
    force = serializers.BooleanField(default=False)


class Ref(Input):
    snapshot_id = serializers.UUIDField(required=False)


class Trial(Ref):
    mode = serializers.ChoiceField(choices=["quick", "heavy"], default="quick")
    params = serializers.DictField(allow_empty=False)

    def validate_params(self, params):
        try:
            return Scenario(params=params).params
        except ValueError as exc:
            raise serializers.ValidationError("需要有限数值参数") from exc


def accepted(request, event, kind, target, params, replay=False):
    if event.status == "archived" and kind in ("analysis", "ingest", "simulation"):
        raise Problem("archived", "归档事件不可重新计算", 409)
    if kind in ("analysis", "simulation") and not replay:
        from casc_ml import VERSION

        params["algorithm_version"] = VERSION
    job = enqueue(request, event, kind, target, params, replay)
    return Response(dict(job_id=str(job.pk), status_url=f"/api/v1/jobs/{job.pk}"), status=202)


def paginate(view, qs, serializer):
    page = view.paginate_queryset(qs)
    return view.get_paginated_response(serializer(page, many=True).data)


def current(event, request, ref=None, required=True):
    pk = ref or request.query_params.get("snapshot_id")
    qs = event.snapshots.filter(status="succeeded")
    if pk:
        return get_object_or_404(qs, pk=pk)
    snapshot = (
        qs.filter(is_active=True).first()
        or qs.filter(summary__is_scenario=False).order_by("-version").first()
    )
    if required and snapshot is None:
        raise Problem("no_snapshot", "尚无成功快照", 409)
    return snapshot


class Events(Managed):
    queryset = DisasterEvent.objects.order_by("-event_time", "id")
    filters = ("region_id", "status", "disaster_type")
    serializer_class = EventSerializer

    @transaction.atomic
    def destroy(self, request, pk=None):
        checked(VersionInput, request.data)
        event = get_object_or_404(self.queryset.select_for_update(), pk=pk)
        expected(request, event.version)
        event.status = "archived"
        event.version += 1
        event.save()
        audit(request.user, "event.archive", event)
        return Response(status=204)

    @action(detail=True)
    def snapshots(self, request, pk=None):
        return paginate(
            self,
            self.get_object().snapshots.order_by("-version"),
            serializer_for(AnalysisSnapshot, ("payload",)),
        )

    @action(detail=True, url_path="ingest-jobs", methods=["post"], write_roles=EXPERT)
    def ingest(self, request, pk=None):
        event = self.get_object()
        inp = checked(IngestInput, request.data)
        try:
            ensure_case(event)
        except ValueError as exc:
            raise Problem("invalid_event_data", str(exc), 409) from exc
        source = get_object_or_404(
            DataSource,
            is_active=True,
            **({"pk": inp["source_id"]} if "source_id" in inp else {"name": SOURCE}),
        )
        return accepted(
            request,
            event,
            "ingest",
            source,
            {"event_version": event.version, "source_version": source.version},
        )

    @action(detail=True, url_path="analysis-jobs", methods=["post"], write_roles=EXPERT)
    def analyze(self, request, pk=None):
        event = self.get_object()
        inp = checked(AnalyzeInput, request.data)
        try:
            ensure_case(event)
            ids = (
                [str(pk) for pk in inp["dataset_ids"]]
                if "dataset_ids" in inp
                else latest_inputs(event)
            )
        except ValueError as exc:
            raise Problem("invalid_event_data", str(exc), 409) from exc
        if Dataset.objects.filter(event=event, pk__in=ids, status="ready").count() != len(ids):
            raise Problem("invalid_dataset", "数据集不属于该事件或状态异常")
        return accepted(
            request,
            event,
            "analysis",
            event,
            dict(event_version=event.version, dataset_ids=sorted(ids), force=inp["force"]),
        )

    @action(
        detail=True, url_path="(?P<kind>overview|signals|rulers|warning/windows|warning|simulation)"
    )
    def read_model(self, request, pk=None, kind=None):
        event = self.get_object()
        snap = current(event, request, required=False)
        if not snap:
            return Response(dict(snapshot_id=None, state="empty", notice="尚无成功快照"))
        data = reading(
            snap,
            kind.split("/")[0],
            request.trace_id,
            metric_key=request.query_params.get("metric_key") if kind == "rulers" else None,
        )
        if kind == "simulation":
            from casc_ml.simulation import HEAVY

            data["plain"] = {**data["plain"], "heavy_params": HEAVY}
        data["historical"] = not snap.is_active
        if kind == "warning/windows":
            data["plain"] = {"windows": data["plain"]["windows"], "level": data["plain"]["level"]}
        return Response(data)

    @action(detail=True, methods=["post"], write_roles=ALL, throttle_scope="scenario")
    def scenarios(self, request, pk=None):
        event = self.get_object()
        inp = checked(Trial, request.data)
        snap = current(event, request, inp.get("snapshot_id"))
        params = inp["params"]
        if inp["mode"] == "heavy":
            if request.user.profile.role not in EXPERT:
                raise Problem("permission_denied", "重仿真仅限专家和管理员", 403)
            from casc_ml.simulation import HEAVY

            if any(
                k not in HEAVY or not HEAVY[k][0] <= v <= HEAVY[k][1] for k, v in params.items()
            ):
                raise Problem("invalid_simulation", "超出物理场重算范围")
            return accepted(
                request,
                event,
                "simulation",
                snap,
                dict(
                    params=params,
                    event_version=event.version,
                    dataset_ids=snap.payload["meta"]["dataset_ids"],
                ),
            )
        return Response(reading(snap, "scenarios", request.trace_id, params=params))

    throttle_scope = None

    @action(detail=True, methods=["get", "post"], write_roles=ALL)
    def reports(self, request, pk=None):
        event = self.get_object()
        if request.method == "GET":
            return paginate(
                self,
                InterpretationReport.objects.filter(event=event).order_by("-created_at"),
                serializer_for(InterpretationReport, ("sections",)),
            )
        snap = current(event, request, checked(Ref, request.data).get("snapshot_id"))
        data = reading(snap, "warning", request.trace_id)
        assessment = WarningAssessment.objects.get(pk=data["assessment_id"])
        return accepted(request, event, "llm_report", snap, dependencies(assessment))

    def get_throttles(self):
        if self.action == "reports" and self.request.method == "POST":
            self.throttle_scope = "reports"
        return super().get_throttles()


class Snapshots(Browse):
    queryset = AnalysisSnapshot.objects.order_by("-created_at")
    filters = ("event_id", "status", "is_active")

    def get_serializer_class(self):
        return serializer_for(AnalysisSnapshot, ("payload",) if self.action == "list" else ())

    def retrieve(self, request, *args, **kwargs):
        snap = self.get_object()
        try:
            validate_snapshot(snap.payload)
        except ValueError as exc:
            raise Problem("invalid_contract", "快照契约校验失败", 422) from exc
        return Response(self.get_serializer(snap).data)

    @action(detail=True)
    def artifacts(self, request, pk=None):
        return paginate(
            self, self.get_object().artifacts.order_by("name"), serializer_for(SnapshotArtifact)
        )

    @action(detail=True, methods=["post"], write_roles=EXPERT)
    @transaction.atomic
    def activate(self, request, pk=None):
        checked(VersionInput, request.data)
        snap = self.get_object()
        event = DisasterEvent.objects.select_for_update().get(pk=snap.event_id)
        if snap.status != "succeeded" or snap.summary.get("is_scenario"):
            raise Problem("invalid_snapshot", "仅能激活正式成功快照", 409)
        active = event.snapshots.filter(is_active=True)
        before = active.first()
        expected(request, before.version if before else 0)
        active.update(is_active=False)
        event.snapshots.filter(pk=pk).update(is_active=True)
        audit(
            request.user,
            "snapshot.activate",
            snap,
            before=before.version if before else None,
            after=snap.version,
        )
        return Response(dict(snapshot_id=pk, is_active=True, version=snap.version))


class Assessments(Browse):
    queryset = WarningAssessment.objects.order_by("-computed_at")
    filters = ("snapshot_id", "policy_id")

    def get_serializer_class(self):
        fields = (
            ("windows", "ruler_states", "response")
            if self.action == "list"
            else ("windows", "ruler_states")
        )

        class AssessmentSerializer(serializer_for(WarningAssessment, fields)):
            # Keep immutable legacy facts intact while exposing the canonical vocabulary.
            state = serializers.SerializerMethodField()

            def get_state(self, obj):
                from casc_ai.rules import STATES

                return STATES[obj.max_level]

        return AssessmentSerializer


class ExportInput(Input):
    format = serializers.ChoiceField(choices=["md", "markdown", "html", "pdf"], default="pdf")


class Reports(Browse):
    queryset = InterpretationReport.objects.order_by("-created_at")
    filters = ("event_id", "snapshot_id")

    def get_serializer_class(self):
        return serializer_for(InterpretationReport, ("sections",) if self.action == "list" else ())

    @action(detail=True, methods=["post"], write_roles=ALL)
    def export(self, request, pk=None):
        report = self.get_object()
        fmt = checked(ExportInput, request.data)["format"]
        return accepted(
            request,
            report.event,
            "report_export",
            report,
            {"format": "md" if fmt == "markdown" else fmt},
        )


def media(uri, download=False):
    import mimetypes

    from casc_data.registry import safe
    from django.http import FileResponse, Http404, HttpResponse

    path = safe(settings.ARTIFACTS_ROOT, uri)
    if not path.is_file():
        raise Http404
    download = download or path.suffix.lower() in {".html", ".htm"}
    if settings.NGINX_MEDIA:
        response = HttpResponse(
            content_type=mimetypes.guess_type(uri)[0] or "application/octet-stream"
        )
        response["X-Accel-Redirect"] = "/protected/" + uri
        if download:
            response["Content-Disposition"] = f'attachment; filename="{path.name}"'
    else:
        response = FileResponse(path.open("rb"), as_attachment=download, filename=path.name)
    response["Content-Security-Policy"] = "default-src 'none'; sandbox"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class Jobs(Browse):
    queryset = BatchJob.objects.order_by("-created_at")
    filters = ("event_id", "job_type", "status")

    def get_serializer_class(self):
        hidden = ("idempotency_key", "log_uri")
        return serializer_for(
            BatchJob, hidden if self.request.user.profile.role in EXPERT else (*hidden, "params")
        )

    @action(detail=True)
    def download(self, request, pk=None):
        job = self.get_object()
        if job.status != "succeeded" or job.job_type != "report_export":
            raise Problem("not_ready", "没有可下载的文件", 409)
        return media(job.result["storage_uri"], True)

    @action(detail=True, roles=EXPERT)
    def log(self, request, pk=None):
        job = self.get_object()
        if not job.log_uri:
            raise Problem("no_log", "暂无任务日志", 404)
        return media(job.log_uri)

    @action(detail=True, methods=["post"], write_roles=EXPERT)
    def cancel(self, request, pk=None):
        checked(Input, request.data)
        job = self.get_object()
        if not self.queryset.filter(pk=pk, status="queued").update(
            status="cancelled", finished_at=timezone.now()
        ):
            raise Problem("not_queued", "只允许取消排队任务", 409)
        audit(request.user, "job.cancel", job)
        return Response({"status": "cancelled"})

    @action(detail=True, methods=["post"])
    def replay(self, request, pk=None):
        checked(Input, request.data)
        job = self.get_object()
        if job.status not in ("failed", "cancelled"):
            raise Problem("not_failed", "仅可重放失败或取消的任务", 409)
        target = {
            "ingest": DataSource,
            "analysis": DisasterEvent,
            "simulation": AnalysisSnapshot,
            "llm_report": AnalysisSnapshot,
            "report_export": InterpretationReport,
        }[job.job_type]
        return accepted(
            request,
            job.event,
            job.job_type,
            get_object_or_404(target, pk=job.target_id),
            job.params,
            True,
        )
