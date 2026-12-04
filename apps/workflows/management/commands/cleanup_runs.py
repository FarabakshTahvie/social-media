import shutil
from datetime import timedelta

from django.core.management import BaseCommand
from django.utils import timezone

from apps.workflows.models import Run
from apps.workflows.runner import workspace_root


class Command(BaseCommand):
    help = "Delete workspace files (not DB rows) of finished runs older than N days."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, days, dry_run, **opts):
        cutoff = timezone.now() - timedelta(days=days)
        runs = Run.objects.filter(created_at__lt=cutoff, status__in=["done", "failed", "cancelled"])
        freed = 0
        for run in runs:
            root = workspace_root(run.id)
            if not root.exists():
                continue
            freed += sum(f.stat().st_size for f in root.rglob("*") if f.is_file())
            self.stdout.write(f"{'would delete' if dry_run else 'deleting'} {root}")
            if not dry_run:
                shutil.rmtree(root)
        self.stdout.write(
            self.style.SUCCESS(
                f"{freed / 1_048_576:.1f} MB {'reclaimable' if dry_run else 'freed'}"
            )
        )
