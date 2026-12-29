from celery import shared_task

from .jobs import expire, perform
from .publication import analyze, ingest


def run(job):
    p = job.params
    if p.get("event_version") != job.event.version:
        raise ValueError("事件已变更，请重新提交")
    if job.job_type == "ingest":
        return {"dataset_ids": ingest(job.event, job.target_id, p["source_version"])}
    from casc_ml import VERSION

    if p.get("algorithm_version") != VERSION:
        raise ValueError("算法版本已变更，请重新提交")
    snap = analyze(
        job.event, job.created_by, p["dataset_ids"], p.get("force", False), p.get("params")
    )
    return dict(
        snapshot_id=str(snap.pk), version=snap.version, is_scenario=snap.summary["is_scenario"]
    )


@shared_task(bind=True)
def offline(self, job_id):
    return perform(self, job_id, run)


@shared_task
def expire_stalled():
    expire()
