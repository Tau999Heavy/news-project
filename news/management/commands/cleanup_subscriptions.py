"""Repair role-invalid subscriptions after imports or bulk account updates.

Run ``python manage.py cleanup_subscriptions`` from the project root.
The command deletes invalid relationship rows, not users or content.
"""

from django.core.management.base import BaseCommand

from news.subscriptions import cleanup_subscriptions


class Command(BaseCommand):
    """Repair all subscriptions in the default database and report totals."""

    help = "Remove non-reader subscriptions and subscriptions to non-journalists."

    def handle(self, *args, **kwargs):
        """Print separate counts for removed publisher and journalist links."""
        publishers, journalists = cleanup_subscriptions()
        self.stdout.write(self.style.SUCCESS(
            f"Removed {publishers} invalid publisher subscriptions and "
            f"{journalists} invalid journalist subscriptions."
        ))
