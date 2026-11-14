"""URL routes for the News Project web interface."""

from django.urls import path
from django.contrib.auth.views import LogoutView

from .views import (
    HomeView,
    HomeLoginView,
    RegisterView,
    CheckRegistrationEmailView,
    MyArticlesView,
    MySubscriptionsView,
    ArticleListView,
    ArticleDetailView,
    UpdateArticleView,
    DeleteArticleView,
    PublisherListView,
    PublisherSubscriptionView,
    CreateArticleView,
    JournalistListView,
    JournalistSubscriptionView,
    ReviewArticlesView,
    NewsletterListView,
    NewsletterDetailView,
    ResubmitArticleView,
    CreatePublisherView,
    RequestRevisionView,
    CreateNewsletterView,
    UpdateNewsletterView,
    DeleteNewsletterView,
    ApproveArticleTemplateView,
)

urlpatterns = [

    path(
        "subscriptions/",
        MySubscriptionsView.as_view(),
        name="my_subscriptions",
    ),

    path(
        "my-articles/",
        MyArticlesView.as_view(),
        name="my_articles",
    ),

    path(
        "articles/review/",
        ReviewArticlesView.as_view(),
        name="review_articles",
    ),

    path(
        "articles/update/<int:pk>/",
        UpdateArticleView.as_view(),
        name="update_article",
    ),

    path(
        "articles/approve/<int:pk>/",
        ApproveArticleTemplateView.as_view(),
        name="approve_article",
    ),

    path(
        "articles/revision/<int:pk>/",
        RequestRevisionView.as_view(),
        name="request_revision",
    ),

    path(
        "articles/delete/<int:pk>/",
        DeleteArticleView.as_view(),
        name="delete_article",
    ),

    path(
        "",
        HomeView.as_view(),
        name="home",
    ),

    path(
        "articles/",
        ArticleListView.as_view(),
        name="articles",
    ),

    path(
        "articles/<int:pk>/",
        ArticleDetailView.as_view(),
        name="article_detail",
    ),

    path(
        "articles/create/",
        CreateArticleView.as_view(),
        name="create_article",
    ),

    path(
        "articles/resubmit/<int:pk>/",
        ResubmitArticleView.as_view(),
        name="resubmit_article",
    ),

    path(
        "newsletters/",
        NewsletterListView.as_view(),
        name="newsletters",
    ),

    path(
        "newsletters/<int:pk>/",
        NewsletterDetailView.as_view(),
        name="newsletter_detail",
    ),

    path(
        "newsletters/create/",
        CreateNewsletterView.as_view(),
        name="create_newsletter",
    ),

    path(
        "newsletters/update/<int:pk>/",
        UpdateNewsletterView.as_view(),
        name="update_newsletter",
    ),

    path(
        "newsletters/delete/<int:pk>/",
        DeleteNewsletterView.as_view(),
        name="delete_newsletter",
    ),

    path(
        "publishers/",
        PublisherListView.as_view(),
        name="publishers",
    ),

    path(
        "publishers/<int:pk>/subscription/",
        PublisherSubscriptionView.as_view(),
        name="publisher_subscription",
    ),

    path(
        "publishers/create/",
        CreatePublisherView.as_view(),
        name="create_publisher",
    ),

    path(
        "journalists/",
        JournalistListView.as_view(),
        name="journalists",
    ),

    path(
        "journalists/<int:pk>/subscription/",
        JournalistSubscriptionView.as_view(),
        name="journalist_subscription",
    ),

    path(
        "register/",
        RegisterView.as_view(),
        name="register",
    ),

    path(
        "register/check-email/",
        CheckRegistrationEmailView.as_view(),
        name="check_registration_email",
    ),

    path(
        "login/",
        HomeLoginView.as_view(
            template_name="news/login.html"
        ),
        name="login",
    ),

    path(
        "logout/",
        LogoutView.as_view(),
        name="logout",
    ),
]
