"""Remove legacy subscription links that conflict with current account roles."""

from django.core.management.base import BaseCommand

from news.subscriptions import cleanup_subscriptions


class Command(BaseCommand):
    """Repair subscriptions after imports or bulk updates that bypass signals."""

    help = "Remove non-reader subscriptions and subscriptions to non-journalists."

    def handle(self, *args, **kwargs):
        publishers, journalists = cleanup_subscriptions()
        self.stdout.write(self.style.SUCCESS(
            f"Removed {publishers} invalid publisher subscriptions and "
            f"{journalists} invalid journalist subscriptions."
        ))
