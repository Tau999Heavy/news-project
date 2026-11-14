"""Database models for the News Project."""

from django.contrib.auth.models import AbstractUser
from django.db import models


DUPLICATE_EMAIL_MESSAGE = "This email address is already registered."


class CustomUser(AbstractUser):
    """Custom user model with roles."""

    email = models.EmailField(
        "email address", blank=True, null=True, default=None, unique=True,
        db_collation="utf8mb4_unicode_ci",
        error_messages={"unique": DUPLICATE_EMAIL_MESSAGE},
    )

    ROLE_CHOICES = [
        ("reader", "Reader"),
        ("editor", "Editor"),
        ("journalist", "Journalist"),
    ]

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
    )

    subscribed_publishers = models.ManyToManyField(
        "Publisher",
        blank=True,
        related_name="subscribers",
    )

    subscribed_journalists = models.ManyToManyField(
        "self",
        blank=True,
        symmetrical=False,
        related_name="journalist_subscribers",
    )

    @property
    def has_editor_access(self):
        """Recognize the Editor role, Editor group, and system administrators."""
        return bool(self.is_authenticated and self.is_active and (
            self.is_superuser or self.role == "editor"
            or (self.pk and self.groups.filter(name="Editor").exists())
        ))

    def save(self, *args, **kwargs):
        """Store absent emails as NULL and trim supplied addresses before saving."""
        self.email = (self.email or "").strip() or None
        super().save(*args, **kwargs)

    def __str__(self):
        """Return the username."""
        return self.username


class Publisher(models.Model):
    """Represents a news publisher."""

    name = models.CharField(
        max_length=100
    )

    description = models.TextField()

    editors = models.ManyToManyField(
        CustomUser,
        related_name="publisher_editors",
        blank=True,
    )

    journalists = models.ManyToManyField(
        CustomUser,
        related_name="publisher_journalists",
        blank=True,
    )

    def __str__(self):
        """Return the publisher name."""
        return self.name


class Article(models.Model):
    """Represents a news article."""

    title = models.CharField(
        max_length=200
    )

    content = models.TextField()

    author = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="articles",
    )

    publisher = models.ForeignKey(
        Publisher,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    approved = models.BooleanField(
        default=False
    )

    editor_feedback = models.TextField(
        blank=True,
    )

    approval_event_id = models.UUIDField(
        null=True, blank=True, editable=False,
    )
    approval_email_sent_at = models.DateTimeField(
        null=True, blank=True, editable=False,
    )

    def reset_approval_delivery(self):
        """Start a new approval cycle after revisions or pending content changes."""
        self.approval_event_id = None
        self.approval_email_sent_at = None

    def can_be_edited_by(self, user):
        """Allow editors, administrators, and the owning journalist to edit."""
        if not user.is_authenticated:
            return False
        return (
            user.has_editor_access
            or (user.role == "journalist" and self.author_id == user.pk)
        )

    def prepare_for_edit_by(self, user):
        """Return changed journalist content to review while keeping revision notes."""
        journalist_edit = user.role == "journalist" and not user.has_editor_access
        if not self.approved or journalist_edit:
            self.reset_approval_delivery()
        if journalist_edit:
            if self.approved:
                self.editor_feedback = ""
            self.approved = False

    def can_be_deleted_by(self, user):
        """Allow owning journalists and editorial users at any approval stage."""
        return self.can_be_edited_by(user)

    def __str__(self):
        """Return the article title."""
        return self.title


class Newsletter(models.Model):
    """Represents a newsletter."""

    title = models.CharField(
        max_length=200
    )

    description = models.TextField()

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    author = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name="newsletters",
    )

    articles = models.ManyToManyField(
        Article,
        blank=True,
    )

    def can_be_edited_by(self, user):
        """Allow editors, administrators, and the owning journalist to edit."""
        if not user.is_authenticated:
            return False
        return (
            user.has_editor_access
            or (user.role == "journalist" and self.author_id == user.pk)
        )

    def can_be_deleted_by(self, user):
        """Use the same ownership rules for newsletter editing and deletion."""
        return self.can_be_edited_by(user)

    def __str__(self):
        """Return the newsletter title."""
        return self.title


class ApprovedArticleLog(models.Model):
    """Stores approved article events."""

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
    )

    approval_event_id = models.UUIDField(
        null=True, blank=True, editable=False, unique=True,
    )

    approved_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        """Return a readable approval record."""
        return (
            f"{self.article.title} "
            f"approved"
        )
