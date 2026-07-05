from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import (
    Article,
    CustomUser,
    Newsletter,
    Publisher,
)


class RegisterForm(UserCreationForm):
    """Register a new user."""

    class Meta:
        model = CustomUser

        fields = (
            "username",
            "email",
            "role",
            "password1",
            "password2",
        )


class PublisherForm(forms.ModelForm):
    """Form used to create and edit publishers."""

    class Meta:
        model = Publisher

        fields = (
            "name",
            "description",
            "editors",
            "journalists",
        )

    def __init__(
        self,
        *args,
        **kwargs
    ):
        """Limit user choices by role."""

        super().__init__(
            *args,
            **kwargs
        )

        self.fields[
            "editors"
        ].queryset = (
            CustomUser.objects.filter(
                role="editor"
            ).order_by(
                "username"
            )
        )

        self.fields[
            "journalists"
        ].queryset = (
            CustomUser.objects.filter(
                role="journalist"
            ).order_by(
                "username"
            )
        )

        self.fields[
            "editors"
        ].help_text = (
            "Hold Ctrl (Cmd on Mac) to select "
            "multiple editors."
        )

        self.fields[
            "journalists"
        ].help_text = (
            "Hold Ctrl (Cmd on Mac) to select "
            "multiple journalists."
        )


class ArticleForm(forms.ModelForm):
    """Form used by journalists to submit articles."""

    class Meta:
        model = Article

        fields = (
            "title",
            "content",
            "publisher",
        )

    def __init__(
        self,
        *args,
        **kwargs
    ):
        """Limit publishers for the current journalist."""

        user = kwargs.pop(
            "user",
            None
        )

        super().__init__(
            *args,
            **kwargs
        )

        if user:

            self.fields[
                "publisher"
            ].queryset = (
                Publisher.objects.filter(
                    journalists=user
                ).order_by(
                    "name"
                )
            )


class ArticleFeedbackForm(forms.ModelForm):
    """Form used by editors to request revisions."""

    class Meta:
        model = Article

        fields = (
            "editor_feedback",
        )

        labels = {
            "editor_feedback": (
                "Revision Request"
            ),
        }

        widgets = {
            "editor_feedback": forms.Textarea(
                attrs={
                    "rows": 8,
                    "placeholder": (
                        "Explain what the journalist "
                        "should improve..."
                    ),
                }
            ),
        }


class NewsletterForm(forms.ModelForm):
    """Form used by editors to create newsletters."""

    class Meta:
        model = Newsletter

        fields = (
            "title",
            "description",
            "articles",
        )

    def __init__(
        self,
        *args,
        **kwargs
    ):
        """Show approved articles only."""

        super().__init__(
            *args,
            **kwargs
        )

        self.fields[
            "articles"
        ].queryset = (
            Article.objects.filter(
                approved=True
            ).order_by(
                "-created_at"
            )
        )

        self.fields[
            "articles"
        ].help_text = (
            "Hold Ctrl (Cmd on Mac) to select "
            "multiple articles."
        )
