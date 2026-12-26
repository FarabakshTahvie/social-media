"""Enqueue all published resume, landing and previously published articles."""

from django.core.management.base import BaseCommand

from apps.sync import articles as sync_articles
from apps.sync.models import SyncRecord
from apps.sync.tasks import enqueue
from apps.workflows import runner
from apps.workflows.models import Run


class Command(BaseCommand):
    help = "Enqueue published resume, landing and articles for FaraBakhsh sync."

    def handle(self, *args, **options):
        count = 0
        skipped = 0
        from apps.resume import service as resume_service

        rv = resume_service.published()
        if rv is not None:
            enqueue(SyncRecord.Kind.RESUME, "resume", rv.sha256)
            count += 1

        try:
            from apps.landing import service as landing_service

            lv = landing_service.published()
            if lv is not None:
                enqueue(SyncRecord.Kind.LANDING, "landing", lv.sha256)
                count += 1
        except ImportError:
            pass

        for rec in SyncRecord.objects.filter(kind=SyncRecord.Kind.ARTICLE).exclude(
            status__in=[SyncRecord.Status.IDLE, SyncRecord.Status.RUNNING]
        ):
            meta = rec.meta or {}
            run_id, path = meta.get("run_id"), meta.get("path")
            run_obj = Run.objects.filter(pk=run_id).first() if run_id and path else None
            # never re-send a version the user did not approve
            if run_obj is None or (
                sync_articles.content_hash(runner.workspace_root(run_obj.pk), path)
                != rec.wanted_sha
            ):
                skipped += 1
                continue
            enqueue(SyncRecord.Kind.ARTICLE, rec.key, rec.wanted_sha, rec.meta)
            count += 1

        self.stdout.write(f"enqueued: {count}, skipped (changed or missing): {skipped}")
