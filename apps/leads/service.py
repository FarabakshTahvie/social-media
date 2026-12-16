from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from apps.leads.models import Campaign
from apps.workflows import registry, runner
from apps.workflows.models import Run

REENQUEUE_QUEUED_S = 900


def enqueue(run_id: str | int):
    from apps.leads import tasks

    tasks.execute.delay(str(run_id))


def start_campaign_run(campaign: Campaign) -> Run | None:
    active = Run.objects.filter(
        workflow="leads",
        status__in=[Run.Status.QUEUED, Run.Status.RUNNING],
        input__campaign_id=campaign.id,
    ).first()
    if active is not None:
        return None

    now = timezone.now()
    run = Run.objects.create(
        workflow="leads",
        title=campaign.name[:200],
        input={"campaign_id": campaign.id},
        token_budget=campaign.token_budget,
        status=Run.Status.QUEUED,
        heartbeat_at=now,
    )
    rid = str(run.id)
    transaction.on_commit(lambda: enqueue(rid))
    return run


def tick():
    now = timezone.now()
    stale_running = now - timedelta(seconds=runner.HEARTBEAT_STALE_S)
    running_orphans = Run.objects.filter(
        workflow="leads",
        status=Run.Status.RUNNING,
    ).filter(heartbeat_at__isnull=True) | Run.objects.filter(
        workflow="leads",
        status=Run.Status.RUNNING,
        heartbeat_at__lt=stale_running,
    )
    for r in running_orphans:
        enqueue(str(r.id))

    stale_queued = now - timedelta(seconds=REENQUEUE_QUEUED_S)
    old_queued = Run.objects.filter(
        workflow="leads",
        status=Run.Status.QUEUED,
    ).filter(heartbeat_at__isnull=True) | Run.objects.filter(
        workflow="leads",
        status=Run.Status.QUEUED,
        heartbeat_at__lt=stale_queued,
    )
    for q in old_queued:
        Run.objects.filter(pk=q.pk).update(heartbeat_at=now)
        enqueue(str(q.id))

    with transaction.atomic():
        qs = Campaign.objects.filter(enabled=True, next_run_at__lte=now)
        if connection.vendor != "sqlite":
            qs = qs.select_for_update(skip_locked=True)
        for camp in qs:
            camp.next_run_at = now + timedelta(hours=camp.interval_hours)
            camp.save(update_fields=["next_run_at"])
            start_campaign_run(camp)


def run(run_id: str | int):
    mode = runner.claim_for_worker(run_id)
    if mode == "skip":
        return

    with runner.heartbeat(run_id):
        if mode == "continue":
            run_obj = Run.objects.get(pk=run_id)
            graph = registry.build("leads", runner.get_checkpointer())
            cfg = {"configurable": {"thread_id": run_obj.thread_id, "run_id": str(run_obj.id)}}
            st = graph.get_state(cfg)
            if st and st.next:
                runner.execute(run_id, continue_=True)
                return
        runner.execute(run_id)
