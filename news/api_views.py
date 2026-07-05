"""REST API views for the News Project."""

import requests

from django.db.models import Q
from rest_framework import status
from rest_framework import generics
from django.core.mail import send_mail
from rest_framework.permissions import (
    IsAuthenticated,
)
from rest_framework.response import Response

from .models import (
    Article,
    ApprovedArticleLog,
)
from .permissions import (
    IsEditor,
    IsJournalist,
    IsEditorOrJournalist,
)

from .serializers import (
    ArticleSerializer,
)


class ApprovedArticleListView(
    generics.ListAPIView
):
    """Return approved articles."""

    serializer_class = (
        ArticleSerializer
    )

    permission_classes = [
        IsAuthenticated,
    ]

    def get_queryset(self):
        """Return all approved articles."""

        return (
            Article.objects.filter(
                approved=True
            )
        )


class ArticleDetailView(
    generics.RetrieveAPIView
):
    """Return a single article."""

    queryset = (
        Article.objects.filter(
            approved=True
        )
    )

    serializer_class = (
        ArticleSerializer
    )

    permission_classes = [
        IsAuthenticated,
    ]


class SubscribedArticleListView(
    generics.ListAPIView
):
    """Return subscribed articles."""

    serializer_class = (
        ArticleSerializer
    )

    permission_classes = [
        IsAuthenticated,
    ]

    def get_queryset(self):
        """Return articles from subscribed sources."""

        user = self.request.user

        return (
            Article.objects.filter(
                Q(
                    author__in=user.
                    subscribed_journalists.all()
                )
                |
                Q(
                    publisher__in=user.
                    subscribed_publishers.all()
                ),
                approved=True,
            )
            .distinct()
        )


class ArticleCreateView(
    generics.CreateAPIView
):
    """Create article."""

    serializer_class = (
        ArticleSerializer
    )

    permission_classes = [
        IsAuthenticated,
        IsJournalist,
    ]

    def perform_create(
        self,
        serializer
    ):
        """Assign the authenticated journalist as author."""
        serializer.save(
            author=self.request.user
        )


class ApproveArticleView(
    generics.GenericAPIView
):
    """Approve article."""

    permission_classes = [
        IsAuthenticated,
        IsEditor,
    ]

    def post(
        self,
        request,
        pk
    ):
        """Approve an article and notify subscribers."""

        article = (
            Article.objects.get(
                pk=pk
            )
        )

        article.approved = True
        article.save()

        subscriber_emails = []

        for reader in (
            article.author.
            journalist_subscribers.all()
        ):
            if reader.email:
                subscriber_emails.append(
                    reader.email
                )

        if (
            article.publisher
        ):
            for reader in (
                article.publisher.
                subscribers.all()
            ):
                if (
                    reader.email
                    not in
                    subscriber_emails
                ):
                    subscriber_emails.append(
                        reader.email
                    )

        if subscriber_emails:

            send_mail(
                subject=(
                    f"New approved article: "
                    f"{article.title}"
                ),
                message=(
                    article.content
                ),
                from_email=None,
                recipient_list=(
                    subscriber_emails
                ),
                fail_silently=False,
            )

        requests.post(
            "http://127.0.0.1:8000/api/approved/",
            json={
                "article_id": article.id
            },
            headers={
                "Authorization":
                request.headers.get(
                    "Authorization"
                )
            },
        )

        serializer = (
            ArticleSerializer(
                article
            )
        )

        return Response(
            serializer.data,
            status=status.HTTP_200_OK,
        )


class ApprovedArticleLogView(
    generics.GenericAPIView
):
    """Log approved article."""

    permission_classes = [
        IsAuthenticated,
    ]

    def post(
        self,
        request
    ):
        """Create an approval log entry."""

        article = (
            Article.objects.get(
                pk=request.data[
                    "article_id"
                ]
            )
        )

        ApprovedArticleLog.objects.create(
            article=article
        )

        return Response(
            {
                "message":
                "Article logged."
            },
            status=status.HTTP_201_CREATED,
        )


class ArticleUpdateDeleteView(
    generics.RetrieveUpdateDestroyAPIView
):
    """Update or delete article."""

    queryset = (
        Article.objects.all()
    )

    serializer_class = (
        ArticleSerializer
    )

    permission_classes = [
        IsAuthenticated,
        IsEditorOrJournalist,
    ]
