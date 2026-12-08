import json
import re
from datetime import timedelta

from django.core.management import BaseCommand
from django.utils import timezone

from apps.panel.models import ChatMessage
from apps.workflows.models import Run, RunMessage, Upload

UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Command(BaseCommand):
    help = "Delete uploads older than N days that no run, message or skill request references."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=14)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument(
            "--include-finished",
            action="store_true",
            help="Also ignore references from finished (done/failed/cancelled) runs.",
        )

    def handle(self, *args, days, dry_run, include_finished=False, **opts):
        used: set[str] = set()
        runs = Run.objects.all()
        if include_finished:
            runs = runs.exclude(
                status__in=[Run.Status.DONE, Run.Status.FAILED, Run.Status.CANCELLED]
            )
        for r in runs.values_list("input", flat=True):
            used |= set(UUID.findall(json.dumps(r)))
        for a in RunMessage.objects.values_list("attachments", flat=True):
            used |= set(map(str, a or []))
        for a in ChatMessage.objects.values_list("attachments", flat=True):
            used |= set(map(str, a or []))
        cutoff = timezone.now() - timedelta(days=days)
        freed = 0
        for u in Upload.objects.filter(created_at__lt=cutoff):
            if str(u.pk) in used:
                continue
            freed += u.size_bytes
            self.stdout.write(f"{'would delete' if dry_run else 'deleting'} {u.path}")
            if not dry_run:
                u.abspath().unlink(missing_ok=True)
                u.delete()
        self.stdout.write(
            self.style.SUCCESS(
                f"{freed / 1_048_576:.1f} MB {'reclaimable' if dry_run else 'freed'}"
            )
        )
