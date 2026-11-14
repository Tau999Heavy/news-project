"""Shared approval, subscriber notification, and idempotent API logging."""

from dataclasses import dataclass
import logging
from smtplib import SMTPException
from uuid import uuid4

import requests
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.core.mail import EmailMessage
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.authtoken.models import Token

from .models import Article, ApprovedArticleLog, CustomUser

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ApprovalResult:
    """Expose a consistent result to the website and API approval views."""

    article: Article
    already_approved: bool = False
    error: str | None = None


class NotificationDeliveryError(Exception):
    """The email backend did not confirm notification delivery."""


def subscriber_emails(article):
    """Include active readers following either source, without duplicate addresses."""
    sources = Q(subscribed_journalists=article.author_id)
    if article.publisher_id:
        sources |= Q(subscribed_publishers=article.publisher_id)
    values = (
        CustomUser.objects.filter(role="reader", is_active=True)
        .filter(sources)
        .exclude(email="")
        .exclude(email__isnull=True)
        .values_list("email", flat=True)
        .distinct()
    )
    addresses = {
        address.strip().casefold(): address.strip()
        for address in values if address.strip()
    }
    return [addresses[key] for key in sorted(addresses)]


def notify_subscribers(article):
    """Use BCC so subscribers cannot see other readers' email addresses."""
    recipients = subscriber_emails(article)
    if not recipients:
        return
    message = EmailMessage(
        subject=f"New approved article: {article.title}",
        body=f"Title: {article.title}\n\n{article.content}",
        from_email=settings.DEFAULT_FROM_EMAIL,
        bcc=recipients,
    )
    if message.send(fail_silently=False) != 1:
        raise NotificationDeliveryError("Notification delivery was not confirmed.")


def post_approval_log(article, editor):
    """POST to the real internal endpoint outside any article row lock."""
    token, _ = Token.objects.get_or_create(user=editor)
    response = requests.post(
        settings.APPROVAL_API_URL,
        json={
            "article_id": article.pk,
            "approval_event_id": str(article.approval_event_id),
        },
        headers={"Authorization": f"Token {token.key}"},
        timeout=settings.APPROVAL_API_TIMEOUT,
        allow_redirects=False,
    )
    response.raise_for_status()
    if response.status_code not in (200, 201):
        raise requests.RequestException("Approval logging was not acknowledged.")
    acknowledgement = response.json()
    if (
        not isinstance(acknowledgement, dict)
        or acknowledgement.get("article_id") != article.pk
        or acknowledgement.get("approval_event_id") != str(article.approval_event_id)
    ):
        raise requests.RequestException("Invalid approval logging acknowledgement.")


def approve_article(*, article_id, editor):
    """Approve once, retry incomplete delivery, and preserve real revision cycles."""
    if not (
        editor.is_authenticated and editor.has_editor_access
    ):
        raise PermissionDenied("Editor accounts only.")

    with transaction.atomic():
        article = get_object_or_404(
            Article.objects.select_for_update(), pk=article_id
        )
        already_approved = article.approved
        if article.approved and article.approval_event_id is None:
            # Existing published content must not trigger retrospective emails.
            return ApprovalResult(article=article, already_approved=True)
        if article.approval_event_id is None:
            article.approval_event_id = uuid4()
        article.approved = True
        try:
            if article.approval_email_sent_at is None:
                notify_subscribers(article)
                article.approval_email_sent_at = timezone.now()
        except (SMTPException, OSError, NotificationDeliveryError):
            article.approved = False
            article.save(update_fields=[
                "approved", "approval_event_id", "approval_email_sent_at",
            ])
            logger.warning(
                "Subscriber notification failed for article %s.",
                article.pk, exc_info=True,
            )
            return ApprovalResult(
                article=article,
                error="Approval could not send subscriber notifications. "
                      "Please try Approve again.",
            )
        article.save(update_fields=[
            "approved", "approval_event_id", "approval_email_sent_at",
        ])
        event_id = article.approval_event_id

    # A callback into this application must not wait on a lock we still hold.
    logged = ApprovedArticleLog.objects.filter(approval_event_id=event_id).exists()
    if not logged:
        try:
            post_approval_log(article, editor)
        except (requests.RequestException, ValueError):
            logger.warning(
                "Approval API logging failed for article %s.",
                article.pk, exc_info=True,
            )
        else:
            logged = True

    with transaction.atomic():
        article = get_object_or_404(
            Article.objects.select_for_update(), pk=article_id
        )
        if article.approval_event_id != event_id:
            return ApprovalResult(
                article=article,
                error="The article changed during approval. Please review it again.",
            )
        # A timeout can occur after the endpoint has already committed its log.
        logged = logged or ApprovedArticleLog.objects.filter(
            approval_event_id=event_id
        ).exists()
        if not logged:
            article.approved = False
            article.save(update_fields=["approved"])
            return ApprovalResult(
                article=article,
                error="Approval logging could not be completed. "
                      "Please try Approve again.",
            )
        article.approved = True
        article.editor_feedback = ""
        article.save(update_fields=["approved", "editor_feedback"])
    return ApprovalResult(article=article, already_approved=already_approved)
