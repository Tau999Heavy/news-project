"""Database models for the News Project."""

from django.contrib.auth.models import AbstractUser
from django.db import models


class CustomUser(AbstractUser):
    """Custom user model with roles."""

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

    def can_be_deleted_by(
        self,
        user
    ):
        """Return whether a user may delete the article."""

        if not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        if (
            user.role == "editor"
            and not self.approved
        ):
            return True

        if (
            user.role == "journalist"
            and self.author == user
            and not self.approved
        ):
            return True

        return False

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

    def can_be_deleted_by(
        self,
        user
    ):
        """Return whether a user may delete the newsletter."""

        if not user.is_authenticated:
            return False

        if user.is_superuser:
            return True

        if user.role == "editor":
            return True

        return False

    def __str__(self):
        """Return the newsletter title."""
        return self.title


class ApprovedArticleLog(models.Model):
    """Stores approved article events."""

    article = models.ForeignKey(
        Article,
        on_delete=models.CASCADE,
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
