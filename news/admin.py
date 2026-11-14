"""Admin configuration for the news application."""

from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied

from .approval import approve_article

from .forms import CustomUserAdminCreationForm, CustomUserAdminForm

from .models import (
    CustomUser,
    Publisher,
    Article,
    Newsletter,
    ApprovedArticleLog,
)


from .permissions_setup import synchronize_role_group


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    """Keep role groups consistent after the admin saves many-to-many fields."""

    form = CustomUserAdminForm
    add_form = CustomUserAdminCreationForm
    fieldsets = UserAdmin.fieldsets + (
        ("News account", {"fields": (
            "role", "subscribed_publishers", "subscribed_journalists",
        )}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("News account", {"fields": ("email", "role")}),
    )
    list_display = UserAdmin.list_display + ("role",)
    list_filter = UserAdmin.list_filter + ("role",)
    filter_horizontal = UserAdmin.filter_horizontal + (
        "subscribed_publishers", "subscribed_journalists",
    )

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        synchronize_role_group(
            form.instance, previous_role=form.initial.get("role")
        )


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    """Keep publication changes in the shared notification and logging workflow."""

    list_display = ("title", "author", "publisher", "approved", "created_at")
    list_filter = ("approved", "publisher")
    search_fields = ("title", "content", "author__username")
    readonly_fields = ("approved", "approval_event_id", "approval_email_sent_at")
    actions = ("approve_selected_articles",)

    def has_approve_permission(self, request):
        """Require both admin change permission and application editorial access."""
        return self.has_change_permission(request) and request.user.has_editor_access

    @admin.action(description="Approve selected articles", permissions=["approve"])
    def approve_selected_articles(self, request, queryset):
        """Approve explicitly, reporting individual failures without bulk updates."""
        if not self.has_approve_permission(request):
            raise PermissionDenied("Editor accounts with admin access only.")
        # Changelist actions run outside the edit form's encompassing transaction,
        # allowing the internal HTTP callback to read the committed approval event.
        for article in queryset.order_by("pk"):
            result = approve_article(article_id=article.pk, editor=request.user)
            if result.error:
                self.message_user(
                    request, f'"{result.article.title}": {result.error}',
                    level=messages.WARNING,
                )
            elif result.already_approved:
                self.message_user(
                    request, f'"{result.article.title}" is already approved.',
                    level=messages.SUCCESS,
                )
            else:
                self.log_change(
                    request, result.article,
                    "Approved article using subscriber notification and API logging.",
                )
                self.message_user(
                    request, f'"{result.article.title}" approved successfully.',
                    level=messages.SUCCESS,
                )

    def save_model(self, request, obj, form, change):
        """Invalidate an incomplete approval attempt when its content changes."""
        if change and {"title", "content", "author", "publisher"}.intersection(
            form.changed_data
        ):
            obj.prepare_for_edit_by(request.user)
        super().save_model(request, obj, form, change)


admin.site.register(Publisher)
admin.site.register(Newsletter)
admin.site.register(ApprovedArticleLog)
