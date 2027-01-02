import json
import logging
from datetime import timedelta

from casc_data.registry import write
from celery.exceptions import SoftTimeLimitExceeded
from common.api import Problem, digest
from django.conf import settings
from django.db import OperationalError, transaction
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError

from apps.audit.models import audit

from .models import BatchJob

QUEUES = {
    "ingest": "ingest",
    "analysis": "analysis",
    "simulation": "analysis",
    "llm_report": "llm",
    "report_export": "report",
}
LIMIT = {
    "ingest": 180,
    "analysis": 900,
    "simulation": 1800,
    "llm_report": 180,
    "report_export": 120,
}
log = logging.getLogger("cascdai")


def enqueue(request, event, kind, target, params, replay=False):
    if kind == "llm_report":
        from apps.llm.models import PersonalLLM

        revision = (
            PersonalLLM.objects.filter(user=request.user).values_list("revision", flat=True).first()
        )
        params = {**params, "llm_revision": str(revision) if revision else None}
    key = request.headers.get("Idempotency-Key")
    if (params.get("force") or replay) and not key:
        raise Problem("key_required", "强制重算或重放需要 Idempotency-Key")
    base = [str(event.pk), request.user.pk, kind, str(target.pk)]
    idem = digest([*base, key or params])
    with transaction.atomic():
        job, new = BatchJob.objects.get_or_create(
            idempotency_key=idem,
            defaults=dict(
                event=event,
                job_type=kind,
                queue=QUEUES[kind],
                target_id=target.pk,
                target_type=target._meta.model_name,
                created_by=request.user,
                params=params,
                trace_id=request.trace_id,
            ),
        )
        if job.params != params:
            raise Problem("idempotency_conflict", "幂等键已绑定其他入参", 409)
        if new:
            audit(request.user, "job.enqueue", job, job_type=kind, trace_id=request.trace_id)
            transaction.on_commit(lambda: dispatch(job))
    return job


def dispatch(job):
    from apps.llm.tasks import interpret
    from apps.report.tasks import export

    from .tasks import offline

    task = {"llm_report": interpret, "report_export": export}.get(job.job_type, offline)
    limit = LIMIT[job.job_type]
    try:
        task.apply_async(
            args=[str(job.pk)],
            queue=job.queue,
            task_id=str(job.pk),
            headers={"trace_id": job.trace_id},
            soft_time_limit=limit,
            time_limit=limit + 30,
        )
    except (BrokerError, OperationalError, ConnectionError):
        finish(job, error="任务投递失败")


def finish(job, result=None, error=""):
    state = "failed" if error else "succeeded"
    uri = f"logs/{job.pk}.json"
    line = json.dumps(
        dict(job_id=str(job.pk), trace_id=job.trace_id, status=state, error=error),
        ensure_ascii=False,
    )
    log.info(line)
    try:
        write(settings.ARTIFACTS_ROOT, uri, line.encode())
    except OSError:
        uri = ""
    updated = BatchJob.objects.filter(pk=job.pk, status__in=["running", "queued"]).update(
        status=state,
        finished_at=timezone.now(),
        error_message=error,
        result=result or {},
        progress=100 if not error else job.progress,
        log_uri=uri,
    )
    if updated and error:
        audit(job.created_by, "job.failed", job, reason=error, trace_id=job.trace_id)


def perform(task, job_id, operation):
    if not BatchJob.objects.filter(pk=job_id, status="queued").update(
        status="running", started_at=timezone.now(), progress=10
    ):
        return
    job = BatchJob.objects.select_related("event", "created_by").get(pk=job_id)
    try:
        result = operation(job)
    except (OperationalError, ConnectionError, TimeoutError) as exc:
        if task.request.retries < 3:
            BatchJob.objects.filter(pk=job.pk, status="running").update(status="queued")
            raise task.retry(exc=exc, countdown=2**task.request.retries, max_retries=3)
        finish(job, error="依赖异常，重试次数耗尽")
        if not settings.CELERY_TASK_ALWAYS_EAGER:
            from config.celery import app

            app.send_task("cascdai.dead_letter", args=[job_id], queue="dead-letter")
    except SoftTimeLimitExceeded:
        finish(job, error="任务超时")
    except Exception as exc:
        log.exception("job=%s trace_id=%s", job_id, job.trace_id)
        finish(
            job,
            error=str(exc)[:240] if type(exc) is ValueError else "处理失败 " + type(exc).__name__,
        )
    else:
        finish(job, result=result)
        return result


def expire():
    now = timezone.now()
    for kind, limit in LIMIT.items():
        for job in BatchJob.objects.filter(
            status="running", job_type=kind, started_at__lt=now - timedelta(seconds=limit + 60)
        ):
            finish(job, error="执行超时或工作进程中断")
