from datetime import timedelta

import pytest
from django.utils import timezone

from apps.leads import service
from apps.leads.models import Campaign, ProfileType
from apps.workflows import registry, runner
from apps.workflows.models import Run

pytestmark = pytest.mark.django_db(transaction=True)


def test_tick_creates_and_enqueues_once(monkeypatch):
    enqueued = []
    monkeypatch.setattr(service, "enqueue", lambda rid: enqueued.append(str(rid)))

    pt = ProfileType.objects.create(slug="co", name="Co")
    now = timezone.now()
    c = Campaign.objects.create(
        name="C1", brief="B1", interval_hours=12, next_run_at=now - timedelta(hours=1)
    )
    c.profile_types.add(pt)

    service.tick()
    assert len(enqueued) == 1
    r = Run.objects.get()
    assert str(r.id) == enqueued[0]
    assert r.status == Run.Status.QUEUED
    c.refresh_from_db()
    assert c.next_run_at > now

    enqueued.clear()
    service.tick()
    assert len(enqueued) == 0


def test_missed_runs_single_catchup(monkeypatch):
    enqueued = []
    monkeypatch.setattr(service, "enqueue", lambda rid: enqueued.append(str(rid)))

    now = timezone.now()
    Campaign.objects.create(
        name="C2", brief="B2", interval_hours=12, next_run_at=now - timedelta(days=5)
    )

    service.tick()
    assert len(enqueued) == 1
    assert Run.objects.count() == 1


def test_claim(monkeypatch):
    r = Run.objects.create(workflow="leads", status=Run.Status.QUEUED)
    assert runner.claim_for_worker(r.id) == "start"
    assert runner.claim_for_worker(r.id) == "skip"

    Run.objects.filter(pk=r.id).update(
        status=Run.Status.RUNNING, heartbeat_at=timezone.now() - timedelta(seconds=200)
    )
    assert runner.claim_for_worker(r.id) == "continue"


def test_heartbeat_updates():
    r = Run.objects.create(workflow="leads", status=Run.Status.RUNNING)
    with runner.heartbeat(r.id, every_s=0.1):
        import time

        time.sleep(0.35)
    r.refresh_from_db()
    assert r.heartbeat_at is not None


def test_is_orphan():
    now = timezone.now()
    r_fresh = Run.objects.create(workflow="leads", status=Run.Status.RUNNING, heartbeat_at=now)
    r_stale = Run.objects.create(
        workflow="leads",
        status=Run.Status.RUNNING,
        heartbeat_at=now - timedelta(seconds=120),
    )
    r_queued = Run.objects.create(workflow="leads", status=Run.Status.QUEUED)
    assert not runner.is_orphan(r_fresh)
    assert runner.is_orphan(r_stale)
    assert not runner.is_orphan(r_queued)


def test_reap(monkeypatch):
    enqueued = []
    monkeypatch.setattr(service, "enqueue", lambda rid: enqueued.append(str(rid)))

    now = timezone.now()
    r1 = Run.objects.create(
        workflow="leads",
        status=Run.Status.RUNNING,
        heartbeat_at=now - timedelta(seconds=120),
    )
    r2 = Run.objects.create(
        workflow="leads",
        status=Run.Status.QUEUED,
        heartbeat_at=now - timedelta(seconds=1000),
    )

    service.tick()
    assert str(r1.id) in enqueued
    assert str(r2.id) in enqueued


def test_service_run_skips_when_not_claimed(monkeypatch):
    called = []
    monkeypatch.setattr(runner, "claim_for_worker", lambda rid: "skip")
    monkeypatch.setattr(runner, "execute", lambda *a, **kw: called.append(1))

    r = Run.objects.create(workflow="leads", status=Run.Status.RUNNING)
    service.run(r.id)
    assert called == []


def test_run_continues_from_checkpoint_or_restarts(monkeypatch):
    exec_calls = []
    monkeypatch.setattr(runner, "claim_for_worker", lambda rid: "continue")
    monkeypatch.setattr(
        runner,
        "execute",
        lambda rid, resume=None, continue_=False: exec_calls.append(continue_),
    )

    r = Run.objects.create(workflow="leads", status=Run.Status.RUNNING)

    class FakeState:
        next = ("collect",)

    class FakeGraph:
        def get_state(self, cfg):
            return FakeState()

    monkeypatch.setattr(registry, "build", lambda slug, cp: FakeGraph())
    service.run(r.id)
    assert exec_calls == [True]
