"""Only publish an atomic snapshot after the whole offline pipeline succeeds."""

from casc_data.registry import CASE, FILES, STAMP, register, verified_files, write
from common.api import digest
from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from .contracts import validate_snapshot
from .models import AnalysisSnapshot, Dataset, DataSource, DisasterEvent, SnapshotArtifact

SOURCE = "吉隆竞赛离线数据"
LOCATION = {"lon": 85.53, "lat": 28.29}
PORT = {"lon": 85.37778, "lat": 28.27972}
EVENT_TIME = "2026-08-26T10:30:00+08:00"


def ensure_case(event):
    if (
        event.disaster_type != "chain"
        or event.location != LOCATION
        or event.gully_location != PORT
        or event.event_time != timezone.datetime.fromisoformat(EVENT_TIME)
    ):
        raise ValueError("吉隆样本只适用于对应的事件时空配置，不能套用至其他事件")


def ingest(event, source_id, source_version=None):
    ensure_case(event)
    source = DataSource.objects.get(pk=source_id, is_active=True)
    if source_version is not None and source.version != source_version:
        raise ValueError("数据源版本已变更，请重新接入")
    if source.config.get("case") != CASE:
        raise ValueError("需要吉隆清洗数据源")
    manifest = list(register(settings.DATA_ROOT, settings.ARTIFACTS_ROOT, event.pk))
    ids = []
    with transaction.atomic():
        for data in manifest:
            row, _ = Dataset.objects.get_or_create(
                event=event,
                source=source,
                name=data["name"],
                checksum=data["checksum"],
                defaults=data,
            )
            ids.append(str(row.pk))
    return ids


def latest_inputs(event):
    qs = Dataset.objects.filter(event=event, status="ready", source__is_active=True).order_by(
        "created_at"
    )
    by_name = {row.name: str(row.pk) for row in qs if row.name in FILES}
    if set(by_name) != set(FILES):
        raise ValueError("请先接入完整的吉隆案例数据")
    return [by_name[n] for n in sorted(by_name)]


def analyze(event, user, ids, force=False, params=None):
    from casc_ml import VERSION
    from casc_ml.pipeline import run

    ensure_case(event)
    dataset = list(Dataset.objects.filter(event=event, status="ready", pk__in=ids).order_by("name"))
    if len(dataset) != len(FILES) or len(dataset) != len(ids):
        raise ValueError("数据集缺失或跨事件")
    files = verified_files(settings.ARTIFACTS_ROOT, dataset)
    context = dict(
        id=str(event.pk),
        name=event.name,
        event_time=EVENT_TIME,
        location=event.location,
        gully=event.gully_location,
        disaster_type=event.disaster_type,
        chain_stages=event.chain_stages,
    )
    config_hash = digest([context, params, [(str(d.pk), d.checksum) for d in dataset]])

    def existing():
        if not force:
            return (
                event.snapshots.filter(
                    status="succeeded", algorithm_version=VERSION, config_hash=config_hash
                )
                .order_by("-version")
                .first()
            )

    if hit := existing():
        return hit
    files_out = []

    def emit(*args):
        files_out.append(args)

    data = run(files, emit, params)
    with transaction.atomic():
        locked = DisasterEvent.objects.select_for_update().get(pk=event.pk)
        if locked.version != event.version:
            raise ValueError("事件已变更，请重新分析")
        if hit := existing():
            return hit
        version = (event.snapshots.aggregate(v=Max("version"))["v"] or 0) + 1
        artifacts = []
        for kind, name, content, bounds, metadata in files_out:
            uri = f"{event.pk}/{version}/{kind}/{name}"
            artifacts.append(
                dict(
                    kind=kind,
                    name=name,
                    bounds=bounds,
                    metadata=metadata,
                    **write(settings.ARTIFACTS_ROOT, uri, content),
                )
            )
        meta = dict(
            algorithm_version=VERSION,
            config_hash=config_hash,
            generated_at=timezone.now().isoformat(),
            evaluation_time=STAMP,
            data_until=STAMP,
        )
        payload = dict(
            contract_version="1.0",
            event=context,
            meta=dict(**meta, dataset_ids=ids, is_scenario=bool(params)),
            artifacts=artifacts,
            **data,
        )
        validate_snapshot(payload)
        if not params:
            event.snapshots.filter(is_active=True).update(is_active=False)
        snap = AnalysisSnapshot.objects.create(
            event=event,
            version=version,
            contract_version="1.0",
            is_active=not params,
            payload=payload,
            created_by=user,
            **meta,
            summary=dict(
                is_scenario=bool(params),
                params=params or {},
                branches=data["modules"]["trigger"]["branches"],
                pi24=data["modules"]["forecast"]["pi24"],
            ),
        )
        SnapshotArtifact.objects.bulk_create(
            [SnapshotArtifact(snapshot=snap, **item) for item in artifacts]
        )
        return snap
