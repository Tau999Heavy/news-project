"""Load private development configuration without built-in secret values."""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv


def load_project_environment(project_root):
    """Read only the project's .env, preserving existing environment values."""
    return load_dotenv(
        Path(project_root) / ".env", override=False, interpolate=False
    )


def required_environment(name):
    """Require a nonblank secret without including its value in errors."""
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise ImproperlyConfigured(
            f"Set {name} in your environment or the project's private .env file. "
            "See .env.example and README.md."
        )
    return value
