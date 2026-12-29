from celery import shared_task

from apps.disaster.jobs import perform

from .services import generate


@shared_task(bind=True)
def interpret(self, job_id):
    return perform(self, job_id, generate)
