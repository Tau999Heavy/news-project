"""Validate subscription changes and remove links invalidated by role changes."""

from django.core.exceptions import ValidationError
from django.db import DEFAULT_DB_ALIAS, transaction
from django.db.models import Q

from .models import CustomUser


def validate_subscription_add(instance, pk_set, reverse, using, journalists=False):
    """Check saved roles for both forward and reverse related-manager additions."""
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
    """Remove invalid links, optionally limited to one account's role change."""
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
