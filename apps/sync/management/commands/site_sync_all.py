"""Enqueue all published resume, landing and previously published articles."""

from django.core.management.base import BaseCommand

from apps.sync.models import SyncRecord
from apps.sync.tasks import enqueue


class Command(BaseCommand):
    help = "Enqueue published resume, landing and articles for FaraBakhsh sync."

    def handle(self, *args, **options):
        count = 0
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
            status=SyncRecord.Status.IDLE
        ):
            enqueue(SyncRecord.Kind.ARTICLE, rec.key, rec.wanted_sha, rec.meta)
            count += 1

        self.stdout.write(f"enqueued: {count}")
