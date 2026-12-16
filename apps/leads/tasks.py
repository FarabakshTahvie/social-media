from celery import shared_task

from apps.leads import service


@shared_task(name="leads.tick", ignore_result=True)
def tick():
    service.tick()


@shared_task(name="leads.execute", ignore_result=True, acks_late=True, reject_on_worker_lost=True)
def execute(run_id: str):
    service.run(run_id)
