"""Management command for configuring user roles."""

from django.core.management.base import BaseCommand
from django.db import transaction

from news.models import CustomUser
from news.permissions_setup import create_groups_permissions, synchronize_role_group


class Command(BaseCommand):
    """Configure role permissions and reconcile existing user memberships."""

    help = "Configure role permissions and synchronize existing users' role groups."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        groups = create_groups_permissions()
        for user in CustomUser.objects.all().iterator():
            synchronize_role_group(user, groups=groups)
        self.stdout.write(self.style.SUCCESS(
            "Roles configured and existing user groups synchronized."
        ))
