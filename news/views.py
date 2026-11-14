"""Template views for the News Project web interface."""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView
from django.shortcuts import get_object_or_404, redirect
from django.http import HttpResponseBadRequest, HttpResponseForbidden, JsonResponse
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.validators import validate_email
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.urls import reverse, reverse_lazy
from django.contrib import messages
from django.views import View
from .approval import approve_article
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
    DetailView,
    ListView,
    TemplateView,
    UpdateView,
)

from .models import (
    Article,
    CustomUser,
    DUPLICATE_EMAIL_MESSAGE,
    Newsletter,
    Publisher,
)


class HomeLoginView(LoginView):
    """Send every successful website login to Home."""

    def get_success_url(self):
        """Ignore requested destinations, including submitted next values."""
        return reverse("home")


class ReviewArticlesView(
    LoginRequiredMixin,
    ListView,
):
    """Display unapproved articles."""

    login_url = reverse_lazy("login")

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
            article.can_edit = article.can_be_edited_by(self.request.user)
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

        if request.user.is_authenticated and not (
            request.user.has_editor_access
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


class DeleteArticleView(LoginRequiredMixin, DeleteView):
    """Confirm and delete articles using ownership and editorial permissions."""

    login_url = reverse_lazy("login")
    model = Article
    template_name = "news/delete_article.html"
    http_method_names = ["get", "post", "head", "options"]

    def get_object(self, queryset=None):
        """Protect both confirmation and the final deletion request."""
        article = super().get_object(queryset)
        if not article.can_be_deleted_by(self.request.user):
            raise PermissionDenied("You cannot delete this article.")
        return article

    def get_success_url(self):
        """Return to the dashboard or list that contained the deleted article."""
        user = self.request.user
        if user.role == "journalist" and not user.has_editor_access:
            return reverse("my_articles")
        return reverse("articles" if self.object.approved else "review_articles")

    def get_context_data(self, **kwargs):
        """Cancel returns to the article or the user's appropriate dashboard."""
        context = super().get_context_data(**kwargs)
        context["cancel_url"] = (
            reverse("article_detail", args=[self.object.pk])
            if self.object.approved else self.get_success_url()
        )
        return context

    def form_valid(self, form):
        """Display the success banner after deletion actually completes."""
        response = super().form_valid(form)
        messages.success(self.request, "Article deleted successfully.")
        return response


class ApproveArticleTemplateView(LoginRequiredMixin, View):
    """Use the shared notification and logging workflow from the review page."""

    login_url = reverse_lazy("login")

    def post(self, request, pk):
        result = approve_article(article_id=pk, editor=request.user)
        if result.error:
            messages.warning(request, result.error)
        elif result.already_approved:
            messages.success(request, f'"{result.article.title}" is already approved.')
        else:
            messages.success(
                request, f'"{result.article.title}" approved successfully.'
            )
        return redirect("review_articles")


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

        if request.user.is_authenticated and not (
            request.user.has_editor_access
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
        form.instance.reset_approval_delivery()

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
            article.can_edit = article.can_be_edited_by(self.request.user)
            article.can_delete = (
                article.can_be_deleted_by(
                    self.request.user
                )
            )

        return articles


class ArticleDetailView(DetailView):
    """Display a published article without exposing pending submissions."""

    model = Article
    template_name = "news/article_detail.html"
    context_object_name = "article"
    queryset = Article.objects.filter(approved=True).select_related(
        "author", "publisher"
    )

    def get_context_data(self, **kwargs):
        """Show editing controls only to the article's authorised users."""
        context = super().get_context_data(**kwargs)
        context["can_edit_article"] = self.object.can_be_edited_by(self.request.user)
        context["can_delete_article"] = self.object.can_be_deleted_by(self.request.user)
        return context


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

        newsletters = (
            Newsletter.objects.select_related("author")
            .annotate(
                approved_article_count=Count(
                    "articles", filter=Q(articles__approved=True)
                )
            )
            .order_by("-created_at")
        )

        for newsletter in newsletters:
            newsletter.can_edit = newsletter.can_be_edited_by(self.request.user)
            newsletter.can_delete = newsletter.can_be_deleted_by(self.request.user)
        return newsletters


class NewsletterDetailView(DetailView):
    """Display a newsletter and only its approved articles."""

    model = Newsletter
    template_name = "news/newsletter_detail.html"
    context_object_name = "newsletter"
    queryset = Newsletter.objects.select_related("author")

    def get_context_data(self, **kwargs):
        """Keep pending articles out of the public reading page."""
        context = super().get_context_data(**kwargs)
        context["articles"] = (
            self.object.articles.filter(approved=True)
            .select_related("author", "publisher")
            .order_by("-created_at")
        )
        context["can_edit_newsletter"] = self.object.can_be_edited_by(
            self.request.user
        )
        context["can_delete_newsletter"] = self.object.can_be_deleted_by(
            self.request.user
        )
        return context


class UpdateNewsletterView(LoginRequiredMixin, UpdateView):
    """Let editors edit any newsletter and journalists edit only their own."""

    login_url = reverse_lazy("login")
    model = Newsletter
    form_class = NewsletterForm
    template_name = "news/update_newsletter.html"
    context_object_name = "newsletter"

    def get_object(self, queryset=None):
        """Apply the same ownership rule used to display editing controls."""
        newsletter = super().get_object(queryset)
        if not newsletter.can_be_edited_by(self.request.user):
            raise PermissionDenied("You cannot edit this newsletter.")
        return newsletter

    def get_success_url(self):
        """Return to the updated newsletter's reading page."""
        return reverse("newsletter_detail", args=[self.object.pk])

    def form_valid(self, form):
        """Save approved article selections while preserving the original author."""
        messages.success(self.request, "Newsletter updated successfully.")
        return super().form_valid(form)


class DeleteNewsletterView(LoginRequiredMixin, DeleteView):
    """Confirm and delete newsletters using the author's ownership rules."""

    login_url = reverse_lazy("login")
    model = Newsletter
    template_name = "news/delete_newsletter.html"
    success_url = reverse_lazy("newsletters")
    http_method_names = ["get", "post", "head", "options"]

    def get_object(self, queryset=None):
        """Protect both the confirmation page and the final POST request."""
        newsletter = super().get_object(queryset)
        if not newsletter.can_be_deleted_by(self.request.user):
            raise PermissionDenied("You cannot delete this newsletter.")
        return newsletter

    def form_valid(self, form):
        """Show confirmation only after the newsletter has been deleted."""
        response = super().form_valid(form)
        messages.success(self.request, "Newsletter deleted successfully.")
        return response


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

    def get_context_data(self, **kwargs):
        """Show subscription state for the current reader only."""
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["subscribed_publisher_ids"] = (
            set(user.subscribed_publishers.values_list("pk", flat=True))
            if user.is_authenticated and user.role == "reader"
            else set()
        )
        return context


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
            CustomUser.objects.filter(role="journalist")
            .annotate(
                published_article_count=Count(
                    "articles", filter=Q(articles__approved=True)
                )
            )
            .order_by("username")
        )

    def get_context_data(self, **kwargs):
        """Show subscription state for the current reader only."""
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["subscribed_journalist_ids"] = (
            set(user.subscribed_journalists.values_list("pk", flat=True))
            if user.is_authenticated and user.role == "reader"
            else set()
        )
        return context


class MySubscriptionsView(LoginRequiredMixin, TemplateView):
    """Display only the signed-in reader's subscribed publishers and journalists."""

    login_url = reverse_lazy("login")
    template_name = "news/my_subscriptions.html"

    def dispatch(self, request, *args, **kwargs):
        """Require a reader account before accessing subscription details."""
        if request.user.is_authenticated and request.user.role != "reader":
            return HttpResponseForbidden("Reader accounts only.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        """Load both groups from the current user's own relationships."""
        context = super().get_context_data(**kwargs)
        context["publishers"] = self.request.user.subscribed_publishers.order_by("name")
        context["journalists"] = (
            self.request.user.subscribed_journalists.filter(role="journalist")
            .order_by("username")
        )
        return context


class ReaderSubscriptionView(LoginRequiredMixin, View):
    """Update the signed-in reader's subscriptions through explicit POST actions."""

    login_url = reverse_lazy("login")

    def post(self, request, pk):
        """Subscribe or unsubscribe without accepting another reader's identity."""
        if request.user.role != "reader":
            return HttpResponseForbidden("Reader accounts only.")

        action = request.POST.get("action")
        if action not in {"subscribe", "unsubscribe"}:
            return HttpResponseBadRequest("Choose subscribe or unsubscribe.")

        source = get_object_or_404(self.queryset, pk=pk)
        subscriptions = getattr(request.user, self.subscription_field)
        if action == "subscribe":
            subscriptions.add(source)
            messages.success(request, f"You are now subscribed to {source}.")
        else:
            subscriptions.remove(source)
            messages.warning(request, f"You have unsubscribed from {source}.")
        success_route = (
            "my_subscriptions"
            if request.POST.get("return_to") == "my_subscriptions"
            else self.success_route
        )
        return redirect(success_route)


class PublisherSubscriptionView(ReaderSubscriptionView):
    """Allow readers to manage their publisher subscriptions."""

    queryset = Publisher.objects.all()
    subscription_field = "subscribed_publishers"
    success_route = "publishers"


class JournalistSubscriptionView(ReaderSubscriptionView):
    """Allow subscriptions to journalist accounts only."""

    queryset = CustomUser.objects.filter(role="journalist")
    subscription_field = "subscribed_journalists"
    success_route = "journalists"


class CheckRegistrationEmailView(View):
    """Check one registration email without returning account details."""

    def post(self, request):
        """Return whether a valid email address is already registered."""
        email = request.POST.get("email", "").strip()
        try:
            validate_email(email)
            if len(email) > CustomUser._meta.get_field("email").max_length:
                raise ValidationError("Email address is too long.")
        except ValidationError:
            response = JsonResponse(
                {"error": "Enter a valid email address."}, status=400
            )
        else:
            response = JsonResponse({
                "registered": CustomUser.objects.filter(
                    email__iexact=email
                ).exists(),
            })
        response["Cache-Control"] = "no-store"
        return response


class RegisterView(CreateView):
    """Register new users."""

    form_class = RegisterForm

    template_name = (
        "news/register.html"
    )

    success_url = reverse_lazy(
        "login"
    )

    def dispatch(self, request, *args, **kwargs):
        """Keep signed-in users out of the registration flow."""

        if request.user.is_authenticated:
            return redirect("home")

        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        """Handle a competing registration without losing the submitted form."""
        try:
            with transaction.atomic():
                self.object = form.save()
        except IntegrityError:
            # Another request may save this email after form validation. Query
            # only after the failed save's transaction has been rolled back.
            email = form.cleaned_data.get("email")
            if email and CustomUser.objects.filter(email__iexact=email).exists():
                form.add_error("email", ValidationError(
                    DUPLICATE_EMAIL_MESSAGE, code="duplicate_email",
                ))
                return self.form_invalid(form)
            raise
        messages.success(
            self.request, "Registration successful. Please log in."
        )
        return redirect(self.get_success_url())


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

        if request.user.is_authenticated and not (
            request.user.has_editor_access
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

        if request.user.is_authenticated and not (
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
    """Allow journalists and editors to create newsletters."""

    login_url = reverse_lazy("login")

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
        """Require an authenticated journalist, editor, or administrator."""

        if request.user.is_authenticated and not (
            request.user.has_editor_access
            or request.user.role == "journalist"
        ):
            return HttpResponseForbidden(
                "Journalist or editor accounts only."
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
        """Assign the logged-in creator as the newsletter author."""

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
            article.can_edit = article.can_be_edited_by(self.request.user)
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


class UpdateArticleView(LoginRequiredMixin, UpdateView):
    """Allow owning journalists and editorial users to edit articles directly."""

    login_url = reverse_lazy("login")
    model = Article
    fields = ("title", "content")
    template_name = "news/update_article.html"
    context_object_name = "article"
    queryset = Article.objects.select_related("author", "publisher")

    def get_object(self, queryset=None):
        """Protect editing regardless of approval or revision-request status."""
        article = super().get_object(queryset)
        if not article.can_be_edited_by(self.request.user):
            raise PermissionDenied("You cannot edit this article.")
        return article

    def get_success_url(self):
        """Return to a dashboard or reading page that can display the article."""
        user = self.request.user
        if user.role == "journalist" and not user.has_editor_access:
            return reverse("my_articles")
        if self.object.approved:
            return reverse("article_detail", args=[self.object.pk])
        return reverse("review_articles")

    def get_context_data(self, **kwargs):
        """Explain when a journalist's published changes need editorial approval."""
        context = super().get_context_data(**kwargs)
        context["cancel_url"] = self.get_success_url()
        context["journalist_edit_needs_review"] = (
            self.object.approved
            and self.request.user.role == "journalist"
            and not self.request.user.has_editor_access
        )
        return context

    def form_valid(self, form):
        """Apply the shared approval policy only when content actually changes."""
        user = self.request.user
        returned_for_review = (
            form.has_changed()
            and form.instance.approved
            and user.role == "journalist"
            and not user.has_editor_access
        )
        if form.has_changed():
            form.instance.prepare_for_edit_by(user)
        if returned_for_review:
            messages.warning(
                self.request, "Article updated and returned for editorial approval."
            )
        else:
            messages.success(self.request, "Article updated.")
        return super().form_valid(form)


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
