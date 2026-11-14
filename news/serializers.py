"""Serializers for the News Project REST API."""

from rest_framework import serializers

from .models import (
    Article,
    CustomUser,
    Newsletter,
    Publisher,
)


class UserSerializer(
    serializers.ModelSerializer
):
    """Serializer for users."""

    class Meta:
        model = CustomUser

        fields = [
            "id",
            "username",
            "email",
            "role",
        ]


class PublisherSerializer(
    serializers.ModelSerializer
):
    """Serializer for publishers."""

    class Meta:
        model = Publisher

        fields = "__all__"


class ArticleSerializer(
    serializers.ModelSerializer
):
    """Serializer for articles with publisher membership checks on writes."""

    def validate_publisher(self, publisher):
        """Require journalists to belong to any publisher they select."""
        if publisher is None:
            return publisher
        request = self.context.get("request")
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            raise serializers.ValidationError(
                "An authenticated account is required to select a publisher."
            )
        editorial_update = self.instance is not None and user.has_editor_access
        if (
            user.role == "journalist"
            and not user.is_superuser
            and not editorial_update
            and not publisher.journalists.filter(pk=user.pk).exists()
        ):
            raise serializers.ValidationError(
                "Choose a publisher you are assigned to, or leave it blank "
                "for an independent article."
            )
        return publisher

    class Meta:
        model = Article

        fields = [
            "id", "title", "content", "created_at", "approved",
            "editor_feedback", "author", "publisher",
        ]

        read_only_fields = [
            "author",
            "created_at",
            "approved",
            "editor_feedback",
        ]


class NewsletterSerializer(
    serializers.ModelSerializer
):
    """Serializer for newsletters."""

    class Meta:
        model = Newsletter

        fields = "__all__"


class ApprovalLogRequestSerializer(serializers.Serializer):
    """Validate the internal approval event receipt without trusting raw input."""

    article_id = serializers.IntegerField(min_value=1)
    approval_event_id = serializers.UUIDField()
