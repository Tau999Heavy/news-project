"""Signal handlers for role groups and valid reader subscriptions."""

from django.db.models.signals import m2m_changed, post_save, pre_save
from django.dispatch import receiver

from .models import CustomUser
from .permissions_setup import synchronize_role_group
from .subscriptions import cleanup_subscriptions, validate_subscription_add


@receiver(pre_save, sender=CustomUser)
def remember_previous_role(
    sender, instance, raw=False, update_fields=None, using=None, **kwargs
):
    """Distinguish an Editor role change from an explicit additional group grant."""
    if raw or (update_fields is not None and "role" not in update_fields):
        return
    instance._previous_role = (
        CustomUser.objects.using(using).filter(pk=instance.pk)
        .values_list("role", flat=True).first() if instance.pk else None
    )


@receiver(post_save, sender=CustomUser)
def assign_user_group(
    sender, instance, created, raw=False, update_fields=None, **kwargs
):
    """Keep role groups in sync on registration and subsequent role changes."""
    if raw:
        return
    if not created and update_fields is not None and "role" not in update_fields:
        return
    synchronize_role_group(
        instance, previous_role=getattr(instance, "_previous_role", None)
    )
    cleanup_subscriptions(using=instance._state.db, user_id=instance.pk)


@receiver(m2m_changed, sender=CustomUser.subscribed_publishers.through)
def validate_publisher_subscriptions(
    sender, instance, action, reverse, pk_set, using, **kwargs
):
    """Allow only reader accounts to subscribe, including via reverse access."""
    if action == "pre_add" and pk_set:
        validate_subscription_add(instance, pk_set, reverse, using)


@receiver(m2m_changed, sender=CustomUser.subscribed_journalists.through)
def validate_journalist_subscriptions(
    sender, instance, action, reverse, pk_set, using, **kwargs
):
    """Require readers as subscribers and journalist accounts as targets."""
    if action == "pre_add" and pk_set:
        validate_subscription_add(instance, pk_set, reverse, using, journalists=True)
