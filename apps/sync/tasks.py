"""Celery tasks and enqueue helpers for FaraBakhsh content sync."""

from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.workflows.guards import safe_error

from .client import Skip, SyncError
from .models import SyncRecord

MAX_AUTO_ATTEMPTS = 12
STALE_RUNNING_MINUTES = 30


def _dispatch(rec: SyncRecord) -> dict:
    if rec.kind == SyncRecord.Kind.RESUME:
        from .resume_push import push_resume

        return push_resume(rec)
    if rec.kind == SyncRecord.Kind.LANDING:
        from .landing_push import push_landing

        return push_landing(rec)
    if rec.kind == SyncRecord.Kind.ARTICLE:
        from .article_push import push_article

        return push_article(rec)
    raise SyncError("validation", f"نوع همگام‌سازی ناشناخته: {rec.kind}")


def enqueue(
    kind: str,
    key: str,
    wanted_sha: str = "",
    meta: dict | None = None,
    *,
    dispatch: bool = True,
) -> SyncRecord:
    """Create/update SyncRecord and schedule sync.run on commit if configured."""
    configured = bool(settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN)
    now = timezone.now()
    rec, _ = SyncRecord.objects.update_or_create(
        kind=kind,
        key=key,
        defaults={
            "wanted_sha": wanted_sha,
            "status": SyncRecord.Status.PENDING if configured else SyncRecord.Status.DISABLED,
            "fatal": False,
            "next_attempt_at": now if configured else None,
            "last_error": "",
            "attempts": 0,
            "meta": meta or {},
        },
    )
    if configured and dispatch:
        pk = rec.pk
        transaction.on_commit(lambda: run.delay(pk))
    return rec


def run_record(record_id: int) -> str:
    """Atomic claim + push for one SyncRecord. Safe to call directly in tests."""
    now = timezone.now()
    claimed = SyncRecord.objects.filter(
        pk=record_id,
        status__in=[SyncRecord.Status.PENDING, SyncRecord.Status.FAILED],
    ).update(status=SyncRecord.Status.RUNNING, started_at=now)
    if not claimed:
        return "skipped"

    rec = SyncRecord.objects.get(pk=record_id)
    # Only this claim may write the outcome: a newer enqueue() must not be overwritten.
    mine = SyncRecord.objects.filter(pk=record_id, status=SyncRecord.Status.RUNNING, started_at=now)
    try:
        res = _dispatch(rec)
    except Skip as exc:
        mine.update(
            status=SyncRecord.Status.IDLE,
            last_error=safe_error(exc)[:500],
            next_attempt_at=None,
        )
        return "skipped"
    except SyncError as exc:
        attempts = rec.attempts + 1
        fatal = exc.is_fatal
        delay_s = min(30 * (2**attempts), 3600)
        mine.update(
            status=SyncRecord.Status.FAILED,
            attempts=attempts,
            fatal=fatal,
            last_error=str(exc)[:500],
            next_attempt_at=None if fatal else (timezone.now() + timedelta(seconds=delay_s)),
        )
        return "fatal" if fatal else "failed"
    except Exception as exc:  # noqa: BLE001
        attempts = rec.attempts + 1
        delay_s = min(30 * (2**attempts), 3600)
        mine.update(
            status=SyncRecord.Status.FAILED,
            attempts=attempts,
            fatal=False,
            last_error=safe_error(exc)[:500],
            next_attempt_at=timezone.now() + timedelta(seconds=delay_s),
        )
        return "failed"

    pushed = {
        "content_sha": rec.wanted_sha,
        "pushed_at": timezone.now(),
        "remote_url": (res or {}).get("url") or rec.remote_url,
    }
    done = mine.update(
        status=SyncRecord.Status.DONE,
        fatal=False,
        last_error="",
        next_attempt_at=None,
        **pushed,
    )
    if not done:
        # Superseded while sending: this version is live now, the newer one stays queued.
        SyncRecord.objects.filter(pk=record_id, status=SyncRecord.Status.PENDING).update(**pushed)
    return "done"


@shared_task(name="sync.run", ignore_result=True)
def run(record_id: int):
    return run_record(record_id)


@shared_task(name="sync.tick", ignore_result=True)
def tick():
    now = timezone.now()
    stale_before = now - timedelta(minutes=STALE_RUNNING_MINUTES)
    SyncRecord.objects.filter(
        status=SyncRecord.Status.RUNNING,
        started_at__lt=stale_before,
    ).update(status=SyncRecord.Status.PENDING, next_attempt_at=now)

    if not (settings.FARABAKHSH_BASE_URL and settings.FARABAKHSH_SYNC_TOKEN):
        return 0

    due = list(
        SyncRecord.objects.filter(
            status__in=[SyncRecord.Status.PENDING, SyncRecord.Status.FAILED],
            fatal=False,
            attempts__lt=MAX_AUTO_ATTEMPTS,
            next_attempt_at__lte=now,
        ).values_list("pk", flat=True)[:20]
    )
    for pk in due:
        run.delay(pk)
    return len(due)
