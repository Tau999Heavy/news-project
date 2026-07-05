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
    """Serializer for articles."""

    class Meta:
        model = Article

        fields = "__all__"

        read_only_fields = [
            "author",
            "created_at",
        ]


class NewsletterSerializer(
    serializers.ModelSerializer
):
    """Serializer for newsletters."""

    class Meta:
        model = Newsletter

        fields = "__all__"
