"""Signal handlers for automatic user group assignment."""

from django.contrib.auth.models import Group
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import CustomUser


@receiver(post_save, sender=CustomUser)
def assign_user_group(
    sender,
    instance,
    created,
    **kwargs
):
    """Assign newly created users to role-based groups."""

    if not created:
        return

    group_name = (
        instance.role.capitalize()
    )

    group, _ = Group.objects.get_or_create(
        name=group_name
    )

    instance.groups.add(group)
