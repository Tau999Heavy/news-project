"""Configure the permissions and membership of the three application roles."""

from django.contrib.auth.models import Group, Permission
from django.db import DEFAULT_DB_ALIAS, transaction

from .models import CustomUser


ROLE_GROUPS = dict(CustomUser.ROLE_CHOICES)
ROLE_PERMISSIONS = {
    "reader": (
        "view_article", "view_newsletter", "view_publisher",
    ),
    "journalist": (
        "add_article", "view_article", "change_article", "delete_article",
        "add_newsletter", "view_newsletter", "change_newsletter",
        "delete_newsletter", "view_publisher",
    ),
    "editor": (
        "view_article", "change_article", "delete_article",
        "add_newsletter", "view_newsletter", "change_newsletter",
        "delete_newsletter", "add_publisher", "view_publisher",
    ),
}


def create_groups_permissions(using=DEFAULT_DB_ALIAS):
    """Set the exact application permissions, shared by every setup entry point."""
    groups = {}
    with transaction.atomic(using=using):
        for role, name in ROLE_GROUPS.items():
            group, _ = Group.objects.using(using).get_or_create(name=name)
            permissions = Permission.objects.using(using).filter(
                content_type__app_label="news", codename__in=ROLE_PERMISSIONS[role],
            )
            group.permissions.set(permissions)
            groups[role] = group
    return groups


def synchronize_role_group(user, groups=None, previous_role=None):
    """Sync the base role while preserving explicitly granted Editor access."""
    using = user._state.db or DEFAULT_DB_ALIAS
    with transaction.atomic(using=using):
        target = None
        if user.role in ROLE_GROUPS:
            if groups is None:
                target, _ = Group.objects.using(using).get_or_create(
                    name=ROLE_GROUPS[user.role]
                )
            else:
                target = groups[user.role]
        current_groups = dict(user.groups.using(using).filter(
            name__in=ROLE_GROUPS.values()
        ).values_list("pk", "name"))
        current_ids = set(current_groups)
        keep_ids = {target.pk} if target else set()
        if previous_role != "editor":
            # An Editor group added to another role is an explicit access grant.
            keep_ids.update(pk for pk, name in current_groups.items()
                            if name.casefold() == "editor")
        unwanted_ids = current_ids - keep_ids
        if unwanted_ids:
            user.groups.remove(*unwanted_ids)
        if target and target.pk not in current_ids:
            user.groups.add(target)

    # Django caches permissions on the user instance after has_perm() is called.
    for attribute in ("_perm_cache", "_group_perm_cache", "_user_perm_cache"):
        user.__dict__.pop(attribute, None)
