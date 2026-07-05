"""Management command for configuring user roles."""

from django.contrib.auth.models import (
    Group,
    Permission,
)
from django.core.management.base import (
    BaseCommand,
)


class Command(BaseCommand):
    """Create roles and permissions."""

    help = (
        "Create groups and "
        "assign permissions."
    )

    def handle(self, *args, **kwargs):

        reader_group, _ = (
            Group.objects.get_or_create(
                name="Reader"
            )
        )

        journalist_group, _ = (
            Group.objects.get_or_create(
                name="Journalist"
            )
        )

        editor_group, _ = (
            Group.objects.get_or_create(
                name="Editor"
            )
        )

        reader_permissions = (
            Permission.objects.filter(
                codename__in=[
                    "view_article",
                    "view_newsletter",
                    "view_publisher",
                ]
            )
        )

        journalist_permissions = (
            Permission.objects.filter(
                codename__in=[
                    "add_article",
                    "view_article",
                    "change_article",
                    "delete_article",
                    "add_newsletter",
                    "view_newsletter",
                    "change_newsletter",
                    "delete_newsletter",
                ]
            )
        )

        editor_permissions = (
            Permission.objects.filter(
                codename__in=[
                    "view_article",
                    "change_article",
                    "delete_article",
                    "view_newsletter",
                    "change_newsletter",
                    "delete_newsletter",
                ]
            )
        )

        reader_group.permissions.set(
            reader_permissions
        )

        journalist_group.permissions.set(
            journalist_permissions
        )

        editor_group.permissions.set(
            editor_permissions
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Roles configured."
            )
        )
