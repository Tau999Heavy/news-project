"""REST API views for the News Project."""

from django.db.models import Q
from rest_framework import status
from rest_framework import generics
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.permissions import (
    IsAuthenticated,
    SAFE_METHODS,
)
from rest_framework.response import Response

from .approval import approve_article

from .models import (
    Article,
    ApprovedArticleLog,
)
from .permissions import (
    IsReader,
    IsEditor,
    IsJournalist,
    IsEditorOrJournalist,
)

from .serializers import (
    ArticleSerializer,
    ApprovalLogRequestSerializer,
)


class ArticleWriteMixin:
    """Share author assignment and editorial state rules across API entry points."""

    def perform_create(self, serializer):
        """Assign the authenticated journalist as author."""
        serializer.save(author=self.request.user)

    def perform_update(self, serializer):
        """Apply the website's approval policy only when data actually changes."""
        article = serializer.instance
        changed = any(
            getattr(article, field) != value
            for field, value in serializer.validated_data.items()
        )
        if changed:
            article.prepare_for_edit_by(self.request.user)
        serializer.save()


class ApprovedArticleListView(ArticleWriteMixin, generics.ListCreateAPIView):
    """List approved articles or accept a journalist's new submission."""

    serializer_class = ArticleSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        """All authenticated roles can read; only journalists can create."""
        permissions = super().get_permissions()
        if self.request.method == "POST":
            permissions.append(IsJournalist())
        return permissions

    def get_queryset(self):
        """Keep pending submissions out of the public collection response."""
        return Article.objects.filter(approved=True)


class ArticleDetailView(ArticleWriteMixin, generics.RetrieveUpdateDestroyAPIView):
    """Read an approved article or update/delete one with ownership checks."""

    queryset = Article.objects.select_related("author", "publisher")
    serializer_class = ArticleSerializer

    def get_permissions(self):
        """Use public read access and protected editorial write permissions."""
        if self.request.method in SAFE_METHODS:
            return [IsAuthenticated()]
        return [IsAuthenticated(), IsEditorOrJournalist()]

    def get_queryset(self):
        """Drafts stay private on reads while authorised users may still edit them."""
        articles = super().get_queryset()
        if self.request.method in SAFE_METHODS:
            return articles.filter(approved=True)
        return articles


class SubscribedArticleListView(
    generics.ListAPIView
):
    """Return subscribed articles."""

    serializer_class = (
        ArticleSerializer
    )

    permission_classes = [
        IsAuthenticated,
        IsReader,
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


class ArticleCreateView(ArticleWriteMixin, generics.CreateAPIView):
    """Keep the original article creation URL available for existing clients."""

    serializer_class = ArticleSerializer
    permission_classes = [IsAuthenticated, IsJournalist]


class ApproveArticleView(generics.GenericAPIView):
    """Use the same approval workflow as the website."""

    permission_classes = [IsAuthenticated, IsEditor]
    serializer_class = ArticleSerializer

    def post(self, request, pk):
        result = approve_article(article_id=pk, editor=request.user)
        if result.error:
            return Response(
                {"detail": result.error, "approved": result.article.approved},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(self.get_serializer(result.article).data)


class ApprovedArticleLogView(generics.GenericAPIView):
    """Receive one idempotent log per current approved article event."""

    permission_classes = [IsAuthenticated, IsEditor]
    serializer_class = ApprovalLogRequestSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        with transaction.atomic():
            article = get_object_or_404(
                Article.objects.select_for_update(), pk=data["article_id"]
            )
            if (
                not article.approved
                or article.approval_event_id != data["approval_event_id"]
            ):
                return Response(
                    {"detail": "This approval event is no longer current."},
                    status=status.HTTP_409_CONFLICT,
                )
            _, created = ApprovedArticleLog.objects.get_or_create(
                approval_event_id=data["approval_event_id"],
                defaults={"article": article},
            )
        return Response(
            {
                "message": "Article logged." if created else "Article already logged.",
                "article_id": article.pk,
                "approval_event_id": str(data["approval_event_id"]),
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ArticleUpdateDeleteView(
    ArticleWriteMixin, generics.RetrieveUpdateDestroyAPIView
):
    """Keep the original ownership-protected management URL available."""

    queryset = Article.objects.select_related("author", "publisher")
    serializer_class = ArticleSerializer
    permission_classes = [IsAuthenticated, IsEditorOrJournalist]
