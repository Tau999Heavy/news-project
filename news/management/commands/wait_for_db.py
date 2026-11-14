"""Wait for the configured database before running container initialization."""

import math
import time

from django.core.management.base import BaseCommand, CommandError
from django.db import InterfaceError, OperationalError, connections


class Command(BaseCommand):
    """Retry transient connection failures for a bounded amount of time."""

    help = "Wait until the configured default database accepts a SELECT 1 query."

    def add_arguments(self, parser):
        parser.add_argument("--timeout", type=float, default=60)
        parser.add_argument("--interval", type=float, default=2)

    def handle(self, *args, **options):
        timeout, interval = options["timeout"], options["interval"]
        if not all(math.isfinite(value) and value > 0 for value in (timeout, interval)):
            raise CommandError("Timeout and interval must be finite positive numbers.")
        connection = connections["default"]
        original_options = connection.settings_dict.get("OPTIONS", {}).copy()
        if connection.vendor == "mysql":
            # Limit each connection attempt as well as the overall retry loop.
            connection.settings_dict["OPTIONS"] = {
                **original_options,
                "connect_timeout": max(1, math.ceil(min(3, timeout))),
            }
        deadline = time.monotonic() + timeout
        try:
            while True:
                try:
                    connection.ensure_connection()
                    with connection.cursor() as cursor:
                        cursor.execute("SELECT 1")
                except (OperationalError, InterfaceError) as error:
                    connection.close()
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise CommandError(
                            f"Database unavailable after {timeout:g} seconds. "
                            "Check database credentials and server/container logs."
                        ) from error
                    self.stdout.write("Database not ready; retrying...")
                    time.sleep(min(interval, remaining))
                else:
                    self.stdout.write(self.style.SUCCESS("Database available."))
                    return
        finally:
            connection.close()
            connection.settings_dict["OPTIONS"] = original_options
