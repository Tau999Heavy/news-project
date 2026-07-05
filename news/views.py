"""Template views for the News Project web interface."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import get_object_or_404, redirect
from django.http import HttpResponseForbidden
from django.core.mail import send_mail
from django.urls import reverse_lazy
from django.contrib import messages
from django.views import View
from .forms import (
    NewsletterForm,
    PublisherForm,
    RegisterForm,
    ArticleForm,
    ArticleFeedbackForm,
)

from django.views.generic import (
    CreateView,
    DeleteView,
    ListView,
    TemplateView,
    UpdateView,
)

from .models import (
    Article,
    CustomUser,
    Newsletter,
    Publisher,
)


class ReviewArticlesView(
    LoginRequiredMixin,
    ListView,
):
    """Display unapproved articles."""

    login_url = "/admin/login/"

    model = Article

    template_name = (
        "news/review_articles.html"
    )

    context_object_name = (
        "articles"
    )

    def get_queryset(
        self
    ):
        """Return unapproved articles."""

        articles = (
            Article.objects.filter(
                approved=False
            )
        )

        for article in articles:
            article.can_delete = (
                article.can_be_deleted_by(
                    self.request.user
                )
            )

        return articles

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict access to editors."""

        if not (
            request.user.is_superuser
            or request.user.role == "editor"
        ):
            return (
                HttpResponseForbidden(
                    "Editors only."
                )
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )


class DeleteArticleView(
    LoginRequiredMixin,
    DeleteView,
):
    """Delete an article."""

    model = Article

    template_name = (
        "news/delete_article.html"
    )

    success_url = reverse_lazy(
        "articles"
    )

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict article deletion."""

        article = self.get_object()

        if not article.can_be_deleted_by(
            request.user
        ):
            return HttpResponseForbidden(
                "You do not have permission to delete this article."
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )

    def delete(
        self,
        request,
        *args,
        **kwargs
    ):
        """Delete the article."""

        messages.success(
            request,
            "Article deleted successfully."
        )

        return super().delete(
            request,
            *args,
            **kwargs
        )


class ApproveArticleTemplateView(
    LoginRequiredMixin,
    View,
):
    """Approve article from template."""

    login_url = "/admin/login/"

    def post(
        self,
        request,
        pk
    ):
        """Approve an article from the review page."""

        if (
            not request.user.is_authenticated
        ):
            return redirect_to_login(
                request.get_full_path()
            )

        if not (
            request.user.is_superuser
            or request.user.role == "editor"
        ):
            return (
                HttpResponseForbidden(
                    "Editors only."
                )
            )

        article = (
            get_object_or_404(
                Article,
                pk=pk,
            )
        )

        article.approved = True
        article.editor_feedback = ""
        article.save()

        recipients = []

        for reader in CustomUser.objects.filter(
            role="reader"
        ):

            if (
                reader.subscribed_journalists.filter(
                    id=article.author.id
                ).exists()
            ):
                if reader.email:
                    recipients.append(
                        reader.email
                    )

            elif (
                article.publisher
                and reader.subscribed_publishers.filter(
                    id=article.publisher.id
                ).exists()
            ):
                if reader.email:
                    recipients.append(
                        reader.email
                    )

        if recipients:

            send_mail(
                subject=(
                    f"New approved article: "
                    f"{article.title}"
                ),
                message=(
                    f"An article you subscribed to "
                    f"has been approved.\n\n"
                    f"Title: {article.title}\n\n"
                    f"{article.content}"
                ),
                from_email=None,
                recipient_list=list(
                    set(recipients)
                ),
                fail_silently=False,
            )

        messages.success(
            request,
            (
                f'"{article.title}" '
                f"approved successfully."
            )
        )

        return redirect(
            "review_articles"
        )


class RequestRevisionView(
    LoginRequiredMixin,
    UpdateView,
):
    """Allow editors to request article revisions."""

    model = Article

    form_class = ArticleFeedbackForm

    template_name = (
        "news/request_revision.html"
    )

    success_url = reverse_lazy(
        "review_articles"
    )

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict access to editors."""

        if not (
            request.user.is_superuser
            or request.user.role == "editor"
        ):
            return HttpResponseForbidden(
                "Editors only."
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )

    def form_valid(
        self,
        form
    ):
        """Save feedback and notify the editor."""

        form.instance.approved = False

        messages.warning(
            self.request,
            (
                "Revision request sent to "
                "the journalist."
            ),
        )

        return super().form_valid(
            form
        )


class HomeView(
    TemplateView
):
    """Display homepage."""

    template_name = (
        "news/home.html"
    )

    def get_context_data(
        self,
        **kwargs
    ):
        """Add dashboard stats."""

        context = (
            super()
            .get_context_data(
                **kwargs
            )
        )

        context[
            "article_count"
        ] = (
            Article.objects.filter(
                approved=True
            ).count()
        )

        context[
            "publisher_count"
        ] = (
            Publisher.objects.count()
        )

        context[
            "journalist_count"
        ] = (
            CustomUser.objects.filter(
                role="journalist"
            ).count()
        )

        context[
            "newsletter_count"
        ] = (
            Newsletter.objects.count()
        )

        return context


class ArticleListView(
    ListView
):
    """Display approved articles."""

    model = Article

    template_name = (
        "news/articles.html"
    )

    context_object_name = (
        "articles"
    )

    def get_queryset(
        self
    ):
        """Return approved articles."""

        articles = (
            Article.objects.filter(
                approved=True
            )
            .order_by(
                "-created_at"
            )
        )

        for article in articles:
            article.can_delete = (
                article.can_be_deleted_by(
                    self.request.user
                )
            )

        return articles


class NewsletterListView(
    ListView
):
    """Display newsletters."""

    model = Newsletter

    template_name = (
        "news/newsletters.html"
    )

    context_object_name = (
        "newsletters"
    )

    def get_queryset(
        self
    ):
        """Return newsletters."""

        return (
            Newsletter.objects.all()
            .order_by(
                "-created_at"
            )
        )


class DeleteNewsletterView(
    LoginRequiredMixin,
    DeleteView,
):
    """Delete a newsletter."""

    model = Newsletter

    template_name = (
        "news/delete_newsletter.html"
    )

    success_url = reverse_lazy(
        "newsletters"
    )

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict newsletter deletion."""

        newsletter = self.get_object()

        if not newsletter.can_be_deleted_by(
            request.user
        ):
            return HttpResponseForbidden(
                "You do not have permission to delete this newsletter."
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )

    def delete(
        self,
        request,
        *args,
        **kwargs
    ):
        """Delete the newsletter."""

        messages.success(
            request,
            "Newsletter deleted successfully."
        )

        return super().delete(
            request,
            *args,
            **kwargs
        )


class PublisherListView(
    ListView
):
    """Display publishers."""

    model = Publisher

    template_name = (
        "news/publishers.html"
    )

    context_object_name = (
        "publishers"
    )


class JournalistListView(
    ListView
):
    """Display journalists."""

    model = CustomUser

    template_name = (
        "news/journalists.html"
    )

    context_object_name = (
        "journalists"
    )

    def get_queryset(
        self
    ):
        """Return journalists."""

        return (
            CustomUser.objects.filter(
                role="journalist"
            )
        )


class RegisterView(CreateView):
    """Register new users."""

    form_class = RegisterForm

    template_name = (
        "news/register.html"
    )

    success_url = reverse_lazy(
        "login"
    )

    def form_valid(self, form):
        """Display a success message after registration."""

        messages.success(
            self.request,
            (
                "Registration successful. "
                "Please log in."
            )
        )

        return super().form_valid(
            form
        )


class CreatePublisherView(
    LoginRequiredMixin,
    CreateView,
):
    """Allow editors to create publishers."""

    model = Publisher

    form_class = PublisherForm

    template_name = (
        "news/create_publisher.html"
    )

    success_url = reverse_lazy(
        "publishers"
    )

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict access to editors."""

        if not (
            request.user.is_superuser
            or request.user.role == "editor"
        ):
            return HttpResponseForbidden(
                "Editors only."
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )


class CreateArticleView(
    LoginRequiredMixin,
    CreateView,
):
    """Allow journalists to submit articles."""

    model = Article

    form_class = ArticleForm

    template_name = (
        "news/create_article.html"
    )

    success_url = reverse_lazy(
        "articles"
    )

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict access to journalists."""

        if not (
            request.user.is_superuser
            or request.user.role == "journalist"
        ):
            return HttpResponseForbidden(
                "Journalists only."
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )

    def get_form_kwargs(
        self
    ):
        """Pass the logged-in user to the form."""

        kwargs = (
            super()
            .get_form_kwargs()
        )

        kwargs[
            "user"
        ] = self.request.user

        return kwargs

    def form_valid(
        self,
        form
    ):
        """Assign the logged-in user as author."""

        form.instance.author = (
            self.request.user
        )

        messages.warning(
            self.request,
            (
                "Article submitted successfully. "
                "It is awaiting editorial approval."
            ),
        )

        return super().form_valid(
            form
        )


class CreateNewsletterView(
    LoginRequiredMixin,
    CreateView,
):
    """Allow editors to create newsletters."""

    model = Newsletter

    form_class = NewsletterForm

    template_name = (
        "news/create_newsletter.html"
    )

    success_url = reverse_lazy(
        "newsletters"
    )

    def dispatch(
        self,
        request,
        *args,
        **kwargs
    ):
        """Restrict access to editors."""

        if not (
            request.user.is_superuser
            or request.user.role == "editor"
        ):
            return HttpResponseForbidden(
                "Editors only."
            )

        return super().dispatch(
            request,
            *args,
            **kwargs
        )

    def form_valid(
        self,
        form
    ):
        """Assign the logged-in editor."""

        form.instance.author = (
            self.request.user
        )

        messages.success(
            self.request,
            "Newsletter created successfully."
        )

        return super().form_valid(
            form
        )


class MyArticlesView(
    LoginRequiredMixin,
    ListView,
):
    """Display articles created by the logged-in journalist."""

    model = Article

    template_name = (
        "news/my_articles.html"
    )

    context_object_name = (
        "articles"
    )

    def get_queryset(
        self
    ):
        """Return the current user's articles."""

        articles = (
            Article.objects.filter(
                author=self.request.user
            )
            .order_by(
                "-created_at"
            )
        )

        for article in articles:
            article.can_delete = (
                article.can_be_deleted_by(
                    self.request.user
                )
            )

        return articles

    def get_context_data(
        self,
        **kwargs
    ):
        """Add article statistics."""

        context = (
            super().get_context_data(
                **kwargs
            )
        )

        articles = self.get_queryset()

        context["pending_count"] = (
            articles.filter(
                approved=False,
                editor_feedback=""
            ).count()
        )

        context["revision_count"] = (
            articles.exclude(
                editor_feedback=""
            ).count()
        )

        context["approved_count"] = (
            articles.filter(
                approved=True
            ).count()
        )

        return context


class UpdateArticleView(
    LoginRequiredMixin,
    UpdateView,
):
    """Allow journalists to edit their own articles."""

    model = Article

    fields = (
        "title",
        "content",
    )

    template_name = (
        "news/update_article.html"
    )

    success_url = reverse_lazy(
        "my_articles"
    )

    def get_queryset(
        self
    ):
        """Return editable articles."""

        return (
            Article.objects.filter(
                author=self.request.user,
                approved=False,
            )
            .exclude(
                editor_feedback=""
            )
        )

    def form_valid(
        self,
        form
    ):
        """Save changes to the article."""

        messages.success(
            self.request,
            "Article updated."
        )

        return super().form_valid(
            form
        )


class ResubmitArticleView(
    LoginRequiredMixin,
    View,
):
    """Resubmit an article for editorial review."""

    def post(
        self,
        request,
        pk,
    ):
        """Clear editor feedback and resubmit."""

        article = get_object_or_404(
            Article,
            pk=pk,
            author=request.user,
            approved=False,
        )

        article.editor_feedback = ""

        article.save()

        messages.success(
            request,
            (
                "Your article has been "
                "resubmitted and is awaiting "
                "editorial review."
            ),
        )

        return redirect(
            "my_articles"
        )
