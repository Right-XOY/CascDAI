from celery import shared_task

from apps.disaster.jobs import perform

from .services import export as render_export


@shared_task(bind=True)
def export(self, job_id):
    return perform(self, job_id, render_export)
