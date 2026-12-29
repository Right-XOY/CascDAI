from common.models import Fact, Record, Versioned, versions
from django.db import models as m
from django.utils import timezone


class Region(Record):
    name = m.CharField(max_length=120)
    code = m.CharField(max_length=64, unique=True)
    parent = m.ForeignKey("self", null=True, blank=True, on_delete=m.PROTECT)
    level = m.CharField(max_length=40, default="basin")
    boundary = m.JSONField(null=True, blank=True)
    version = m.PositiveIntegerField(default=1, editable=False)

    class Meta:
        db_table = "regions"


class DisasterEvent(Record):
    region = m.ForeignKey(Region, on_delete=m.PROTECT)
    name = m.CharField(max_length=160)
    disaster_type = m.CharField(max_length=40, default="chain")
    chain_stages = m.JSONField(default=list, blank=True)
    event_time = m.DateTimeField(db_index=True)
    location = m.JSONField()
    gully_location = m.JSONField(null=True, blank=True)
    status = m.CharField(
        max_length=16,
        choices=[(k, k) for k in ("draft", "active", "archived")],
        default="draft",
        db_index=True,
    )
    description = m.TextField(blank=True)
    version = m.PositiveIntegerField(default=1, editable=False)

    class Meta:
        db_table = "disaster_events"


class DataSource(Record):
    name = m.CharField(max_length=160, unique=True)
    source_type = m.CharField(max_length=64)
    provider = m.CharField(max_length=100, blank=True)
    description = m.TextField(blank=True)
    config = m.JSONField(default=dict, blank=True)
    is_active = m.BooleanField(default=True)
    version = m.PositiveIntegerField(default=1, editable=False)

    class Meta:
        db_table = "data_sources"


class FileFields(m.Model):
    name = m.CharField(max_length=180)
    storage_uri = m.TextField()
    format = m.CharField(max_length=20)
    size_bytes = m.PositiveBigIntegerField()
    checksum = m.CharField(max_length=64)
    metadata = m.JSONField(default=dict)

    class Meta:
        abstract = True


class Dataset(Record, FileFields):
    event = m.ForeignKey(DisasterEvent, on_delete=m.PROTECT)
    source = m.ForeignKey(DataSource, on_delete=m.PROTECT)
    category = m.CharField(max_length=40, db_index=True)
    crs = m.CharField(max_length=50, blank=True)
    temporal_start = m.DateTimeField(null=True)
    temporal_end = m.DateTimeField(null=True)
    spatial_extent = m.JSONField(null=True)
    quality_summary = m.JSONField(default=dict)
    status = m.CharField(max_length=20, default="ready", db_index=True)
    ingested_at = m.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "datasets"
        constraints = [
            m.UniqueConstraint(
                fields=["event", "source", "name", "checksum"], name="unique_dataset_content"
            )
        ]


class AnalysisSnapshot(Fact):
    event = m.ForeignKey(DisasterEvent, on_delete=m.PROTECT, related_name="snapshots")
    version = m.PositiveIntegerField()
    contract_version = m.CharField(max_length=16)
    algorithm_version = m.CharField(max_length=64)
    config_hash = m.CharField(max_length=64)
    status = m.CharField(max_length=20, default="succeeded")
    payload = m.JSONField()
    summary = m.JSONField(default=dict)
    is_active = m.BooleanField(default=False)
    evaluation_time = m.DateTimeField()
    data_until = m.DateTimeField()
    generated_at = m.DateTimeField()
    created_by = m.ForeignKey("auth.User", on_delete=m.PROTECT, null=True)

    class Meta:
        db_table = "analysis_snapshots"
        constraints = versions("snapshot", "event") + [
            m.CheckConstraint(
                condition=m.Q(is_active=False) | m.Q(status="succeeded"),
                name="active_requires_success",
            )
        ]
        indexes = [
            m.Index(fields=["event", "status", "-generated_at"]),
            m.Index(fields=["event", "algorithm_version", "config_hash"]),
        ]


class SnapshotArtifact(Fact, FileFields):
    snapshot = m.ForeignKey(AnalysisSnapshot, on_delete=m.PROTECT, related_name="artifacts")
    kind = m.CharField(max_length=32)
    bounds = m.JSONField(null=True)

    class Meta:
        db_table = "snapshot_artifacts"
        indexes = [m.Index(fields=["snapshot", "kind"])]


class BatchJob(Record):
    event = m.ForeignKey(DisasterEvent, on_delete=m.PROTECT)
    job_type = m.CharField(max_length=32)
    queue = m.CharField(max_length=20)
    target_type = m.CharField(max_length=24)
    target_id = m.UUIDField()
    status = m.CharField(max_length=20, default="queued")
    progress = m.PositiveSmallIntegerField(default=0)
    idempotency_key = m.CharField(max_length=64, unique=True, null=True)
    params = m.JSONField(default=dict)
    result = m.JSONField(default=dict)
    error_message = m.TextField(blank=True)
    log_uri = m.TextField(blank=True)
    trace_id = m.CharField(max_length=80)
    created_by = m.ForeignKey("auth.User", on_delete=m.PROTECT, null=True)
    started_at = m.DateTimeField(null=True)
    finished_at = m.DateTimeField(null=True)

    class Meta:
        db_table = "batch_jobs"
        constraints = [m.CheckConstraint(condition=m.Q(progress__lte=100), name="bounded_progress")]
        indexes = [
            m.Index(fields=["job_type", "status"]),
            m.Index(fields=["target_type", "target_id"]),
            m.Index(fields=["-created_at"]),
        ]


class ThresholdRule(Versioned):
    event_type = m.CharField(max_length=40)
    metric_key = m.CharField(max_length=64)
    display_name = m.CharField(max_length=100)
    plain_name = m.CharField(max_length=100)
    unit = m.CharField(max_length=30, blank=True)
    direction = m.CharField(
        max_length=16, choices=[(k, k) for k in ("higher_worse", "lower_worse")]
    )
    bands = m.JSONField()
    thresholds = m.JSONField()
    plain_meaning_template = m.TextField()

    class Meta:
        db_table = "threshold_rules"
        constraints = versions("threshold", "event_type", "metric_key")


class WarningPolicy(Versioned):
    event_type = m.CharField(max_length=40)
    name = m.CharField(max_length=100)
    policy_schema_version = m.CharField(max_length=16, default="1.0")
    levels = m.JSONField()
    window_rules = m.JSONField()

    class Meta:
        db_table = "warning_policies"
        constraints = versions("policy", "event_type")


class WarningAssessment(Fact):
    snapshot = m.ForeignKey(AnalysisSnapshot, on_delete=m.PROTECT)
    policy = m.ForeignKey(WarningPolicy, on_delete=m.PROTECT)
    policy_version = m.PositiveIntegerField()
    threshold_digest = m.CharField(max_length=64)
    max_level = m.PositiveSmallIntegerField()
    state = m.CharField(max_length=20)
    windows = m.JSONField()
    ruler_states = m.JSONField()
    plain_summary = m.TextField()
    computed_at = m.DateTimeField(default=timezone.now)
    response = m.JSONField()

    class Meta:
        db_table = "warning_assessments"
        constraints = [
            m.UniqueConstraint(
                fields=["snapshot", "policy_version", "threshold_digest"], name="one_assessment"
            )
        ]
        indexes = [m.Index(fields=["snapshot", "-computed_at"])]
