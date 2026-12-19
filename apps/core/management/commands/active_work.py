"""Print the count of active non-leads runs (used by deploy/update.sh)."""

from django.core.management.base import BaseCommand
from django.db.models import Q

from apps.workflows.models import Run


class Command(BaseCommand):
    help = "Print number of active non-leads runs."

    def handle(self, *args, **options):
        count = (
            Run.objects.exclude(workflow="leads")
            .filter(Q(busy=True) | Q(status__in=[Run.Status.QUEUED, Run.Status.RUNNING]))
            .count()
        )
        self.stdout.write(str(count))
