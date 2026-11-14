"""Private configuration must work without publishing or defaulting secrets."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase

from news_project.environment import load_project_environment, required_environment


class PrivateConfigurationTests(SimpleTestCase):
    """Check local files, environment precedence and fresh settings imports."""

    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_project_file_supplies_missing_environment_values(self):
        (self.root / ".env").write_text(
            "PRIVATE_SAMPLE='from-file'\n", encoding="utf-8"
        )
        with patch.dict(os.environ, {}, clear=True):
            self.assertTrue(load_project_environment(self.root))
            self.assertEqual(required_environment("PRIVATE_SAMPLE"), "from-file")

    def test_existing_environment_takes_precedence_over_the_file(self):
        (self.root / ".env").write_text(
            "PRIVATE_SAMPLE='from-file'\n", encoding="utf-8"
        )
        with patch.dict(os.environ, {"PRIVATE_SAMPLE": "from-environment"}, clear=True):
            load_project_environment(self.root)
            self.assertEqual(required_environment("PRIVATE_SAMPLE"), "from-environment")

    def test_secret_values_are_not_interpolated(self):
        (self.root / ".env").write_text(
            "PRIVATE_SAMPLE='keep#${OTHER_SAMPLE}'\n", encoding="utf-8"
        )
        with patch.dict(os.environ, {"OTHER_SAMPLE": "must-not-expand"}, clear=True):
            load_project_environment(self.root)
            self.assertEqual(
                required_environment("PRIVATE_SAMPLE"), "keep#${OTHER_SAMPLE}"
            )

    def test_missing_file_still_allows_environment_only_configuration(self):
        with patch.dict(os.environ, {"PRIVATE_SAMPLE": "provided"}, clear=True):
            self.assertFalse(load_project_environment(self.root))
            self.assertEqual(required_environment("PRIVATE_SAMPLE"), "provided")

    def test_parent_directory_files_are_not_used(self):
        (self.root / ".env").write_text(
            "PRIVATE_SAMPLE='parent-value'\n", encoding="utf-8"
        )
        child = self.root / "project"
        child.mkdir()
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(load_project_environment(child))
            self.assertNotIn("PRIVATE_SAMPLE", os.environ)

    def test_missing_or_blank_required_values_fail_with_configuration_help(self):
        for value in (None, "", "   "):
            with self.subTest(value=value), patch.dict(os.environ, {}, clear=True):
                if value is not None:
                    os.environ["PRIVATE_SAMPLE"] = value
                with self.assertRaisesMessage(
                    ImproperlyConfigured, "Set PRIVATE_SAMPLE"
                ):
                    required_environment("PRIVATE_SAMPLE")

    def test_valid_values_are_returned_without_changing_password_characters(self):
        with patch.dict(os.environ, {"PRIVATE_SAMPLE": "  exact#value$  "}, clear=True):
            self.assertEqual(
                required_environment("PRIVATE_SAMPLE"), "  exact#value$  "
            )

    def settings_process(self, values, local_file=None):
        """Import an isolated settings copy without reading the real local .env."""
        package = self.root / "news_project"
        package.mkdir()
        source = Path(__file__).resolve().parents[1] / "news_project"
        for name in ("__init__.py", "environment.py", "settings.py"):
            shutil.copyfile(source / name, package / name)
        if local_file:
            (self.root / ".env").write_text(local_file, encoding="utf-8")
        environment = os.environ.copy()
        for name in ("DJANGO_SECRET_KEY", "DB_PASSWORD", "PYTHON_DOTENV_DISABLED"):
            environment.pop(name, None)
        environment.update(values)
        environment["PYTHONPATH"] = str(self.root)
        script = (
            "import json; from news_project import settings; "
            "print(json.dumps({'key': bool(settings.SECRET_KEY), "
            "'password': bool(settings.DATABASES['default']['PASSWORD']), "
            "'engine': settings.DATABASES['default']['ENGINE']}))"
        )
        return subprocess.run(
            [sys.executable, "-B", "-c", script], cwd=self.root, env=environment,
            capture_output=True, text=True, timeout=15,
        )

    def test_fresh_settings_require_a_supplied_django_signing_key(self):
        result = self.settings_process({"DB_PASSWORD": "non-live-test-value"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Set DJANGO_SECRET_KEY", result.stderr)
        self.assertNotIn("non-live-test-value", result.stderr)

    def test_fresh_settings_require_a_supplied_database_password(self):
        result = self.settings_process({
            "DJANGO_SECRET_KEY": "non-live-test-signing-key",
        })
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Set DB_PASSWORD", result.stderr)
        self.assertNotIn("non-live-test-signing-key", result.stderr)

    def test_fresh_settings_can_load_private_file_configuration(self):
        result = self.settings_process({}, (
            "DJANGO_SECRET_KEY='non-live-test-signing-key'\n"
            "DB_PASSWORD='non-live-test-value'\n"
        ))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), {
            "key": True, "password": True, "engine": "django.db.backends.mysql",
        })
