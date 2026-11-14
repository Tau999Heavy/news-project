"""Enforce reader subscriptions and repair links after account-role changes.

Related-manager signals call the validator before adding links. Imports and
bulk updates that bypass signals can use the cleanup helper afterwards.
"""

from django.core.exceptions import ValidationError
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Q

from .models import CustomUser


def validate_subscription_add(instance, pk_set, reverse, using, journalists=False):
    """Reject links whose stored account roles cannot form a subscription.

    Args:
        instance: Account or publisher on the related manager being changed.
        pk_set: Primary keys proposed for addition by the manager.
        reverse: Whether the change comes from the reverse manager.
        using: Database alias supplied by the many-to-many signal.
        journalists: Whether targets are journalists rather than publishers.

    Call within the related manager's transaction: stored role rows are
    locked to serialize additions with concurrent role changes.

    Raises `django.core.exceptions.ValidationError` if a subscriber is not
    a reader, or a journalist subscription targets another account role.
    """
    subscriber_ids = set(pk_set) if reverse else {instance.pk}
    journalist_ids = (
        ({instance.pk} if reverse else set(pk_set)) if journalists else set()
    )
    # Related-manager additions already run in a transaction. Lock role rows so
    # concurrent role changes cannot leave an invalid subscription after this add.
    roles = dict(CustomUser.objects.using(using).select_for_update().filter(
        pk__in=subscriber_ids | journalist_ids
    ).order_by('pk').values_list('pk', 'role'))
    if any(roles.get(pk) != 'reader' for pk in subscriber_ids):
        raise ValidationError('Only reader accounts can hold subscriptions.')
    if any(roles.get(pk) != 'journalist' for pk in journalist_ids):
        raise ValidationError(
            'Journalist subscriptions must point to journalist accounts.'
        )


def cleanup_subscriptions(using=DEFAULT_DB_ALIAS, user_id=None):
    """Delete invalid subscription links atomically, preserving valid links.

    Args:
        using: Database alias containing the subscriptions to repair.
        user_id: Optional account ID; checks links owned by that account
            and journalist links targeting it. None checks all accounts.

    Returns:
        tuple: Counts of deleted publisher and journalist links, in order.
    """
    publisher_links = CustomUser.subscribed_publishers.through
    publishers = publisher_links.objects.using(using).exclude(
        customuser__role='reader'
    )
    journalist_links = CustomUser.subscribed_journalists.through
    journalists = journalist_links.objects.using(using).exclude(
        from_customuser__role='reader', to_customuser__role='journalist'
    )
    if user_id is not None:
        publishers = publishers.filter(customuser_id=user_id)
        journalists = journalists.filter(
            Q(from_customuser_id=user_id) | Q(to_customuser_id=user_id)
        )
    with transaction.atomic(using=using):
        publisher_count = publishers.delete()[0]
        journalist_count = journalists.delete()[0]
    return publisher_count, journalist_count
