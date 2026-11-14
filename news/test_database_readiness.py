"""Database readiness checks used by the Docker entrypoint."""

from io import StringIO
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import InterfaceError, OperationalError, ProgrammingError
from django.test import SimpleTestCase


class DatabaseReadinessTests(SimpleTestCase):
    """Startup retries transient failures, stops on timeout and restores options."""

    def setUp(self):
        self.connection = MagicMock()
        self.connection.vendor = "mysql"
        self.connection.settings_dict = {"OPTIONS": {"charset": "utf8mb4"}}
        connections_patch = patch("news.management.commands.wait_for_db.connections")
        self.connections = connections_patch.start()
        self.connections.__getitem__.return_value = self.connection
        self.addCleanup(connections_patch.stop)
        sleep_patch = patch("news.management.commands.wait_for_db.time.sleep")
        self.sleep = sleep_patch.start()
        self.addCleanup(sleep_patch.stop)
        clock_patch = patch(
            "news.management.commands.wait_for_db.time.monotonic", return_value=0
        )
        self.clock = clock_patch.start()
        self.addCleanup(clock_patch.stop)
        self.output = StringIO()

    def run_command(self, **options):
        call_command("wait_for_db", stdout=self.output, skip_checks=True, **options)

    def test_available_database_is_checked_without_waiting(self):
        self.run_command()
        cursor = self.connection.cursor.return_value.__enter__.return_value
        cursor.execute.assert_called_once_with("SELECT 1")
        self.sleep.assert_not_called()
        self.assertIn("Database available.", self.output.getvalue())
        self.assertEqual(
            self.connection.settings_dict["OPTIONS"], {"charset": "utf8mb4"}
        )
        self.connection.close.assert_called()

    def test_connection_errors_are_retried_until_the_database_is_available(self):
        self.connection.ensure_connection.side_effect = [
            OperationalError("Starting"), InterfaceError("Reconnecting"), None,
        ]
        self.run_command(timeout=10, interval=1)
        self.assertEqual(self.connection.ensure_connection.call_count, 3)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertIn("retrying", self.output.getvalue())
        self.assertIn("Database available.", self.output.getvalue())

    def test_accepting_connections_is_not_enough_until_a_query_succeeds(self):
        cursor = self.connection.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = [OperationalError("Not ready for queries"), None]
        self.run_command(timeout=5, interval=1)
        self.assertEqual(cursor.execute.call_count, 2)
        self.sleep.assert_called_once_with(1)
        self.assertIn("Database available.", self.output.getvalue())

    def test_unavailable_database_stops_at_the_deadline(self):
        self.connection.ensure_connection.side_effect = OperationalError("Unavailable")
        self.clock.side_effect = [0, 0, 2]
        with self.assertRaisesMessage(
            CommandError, "Database unavailable after 1 seconds"
        ):
            self.run_command(timeout=1, interval=2)
        self.sleep.assert_called_once_with(1)
        self.assertEqual(self.connection.ensure_connection.call_count, 2)
        self.assertEqual(
            self.connection.settings_dict["OPTIONS"], {"charset": "utf8mb4"}
        )
        self.assertNotIn("Database available.", self.output.getvalue())

    def test_timeout_and_interval_must_be_finite_positive_numbers(self):
        for option in ("timeout", "interval"):
            for value in (0, -1, float("nan"), float("inf")):
                with self.subTest(option=option, value=value):
                    with self.assertRaisesMessage(
                        CommandError, "finite positive numbers"
                    ):
                        self.run_command(**{option: value})
        self.connection.ensure_connection.assert_not_called()
        self.sleep.assert_not_called()

    def test_non_connection_errors_fail_immediately_and_restore_options(self):
        cursor = self.connection.cursor.return_value.__enter__.return_value
        cursor.execute.side_effect = ProgrammingError("Unexpected schema error")
        with self.assertRaises(ProgrammingError):
            self.run_command()
        self.sleep.assert_not_called()
        self.assertEqual(
            self.connection.settings_dict["OPTIONS"], {"charset": "utf8mb4"}
        )
        self.connection.close.assert_called()
