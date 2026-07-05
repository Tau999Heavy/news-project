"""URL routes for the News Project REST API."""

from django.urls import path

from .api_views import (
    ApproveArticleView,
    ApprovedArticleListView,
    ArticleDetailView,
    SubscribedArticleListView,
    ArticleCreateView,
    ApprovedArticleLogView,
    ArticleUpdateDeleteView,
)


urlpatterns = [

    path(
        "articles/",
        ApprovedArticleListView.as_view(),
        name="api_articles",
    ),

    path(
        "articles/subscribed/",
        SubscribedArticleListView.as_view(),
        name="api_subscribed_articles",
    ),

    path(
        "articles/create/",
        ArticleCreateView.as_view(),
        name="api_article_create",
    ),

    path(
        "articles/<int:pk>/approve/",
        ApproveArticleView.as_view(),
        name="api_article_approve",
    ),

    path(
        "approved/",
        ApprovedArticleLogView.as_view(),
        name="api_approved",
    ),

    path(
        "articles/<int:pk>/manage/",
        ArticleUpdateDeleteView.as_view(),
        name="api_article_manage",
    ),

    path(
        "articles/<int:pk>/",
        ArticleDetailView.as_view(),
        name="api_article_detail",
    ),
]
