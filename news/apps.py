"""Application configuration for the news app."""

from django.apps import AppConfig


class NewsConfig(AppConfig):
    """Configuration for the news app."""

    default_auto_field = (
        "django.db.models.BigAutoField"
    )

    name = "news"

    def ready(self):
        """Import signal handlers."""

        import news.signals  # noqa: F401
