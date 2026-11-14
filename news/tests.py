"""Automated tests for the News Project API and web interface."""

from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from .models import (
    Article,
    CustomUser,
    Newsletter,
    Publisher,
)


class ArticleAPITests(
    APITestCase
):
    """API tests."""

    def setUp(self):
        """Create common test data."""

        self.journalist = (
            CustomUser.objects.create_user(
                username="journalist",
                password="testpass123",
                role="journalist",
            )
        )

    def test_journalist_can_create_article(
        self
    ):
        """Verify that journalists can create articles."""

        self.client.force_authenticate(
            user=self.journalist
        )

        response = self.client.post(
            "/api/articles/create/",
            {
                "title": "Test Article",
                "content": "Test content",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_reader_cannot_create_article(
        self
    ):
        """Verify that readers cannot create articles."""

        reader = (
            CustomUser.objects.create_user(
                username="reader",
                password="testpass123",
                role="reader",
            )
        )

        self.client.force_authenticate(
            user=reader
        )

        response = self.client.post(
            "/api/articles/create/",
            {
                "title": "Blocked Article",
                "content": "Should fail",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    @patch("news.approval.post_approval_log")
    def test_editor_can_approve_article(
        self,
        mock_post
    ):
        """Verify that editors can approve articles."""

        editor = (
            CustomUser.objects.create_user(
                username="editor",
                password="testpass123",
                role="editor",
            )
        )

        article = (
            Article.objects.create(
                title="Pending Article",
                content="Needs approval",
                author=self.journalist,
            )
        )

        self.client.force_authenticate(
            user=editor
        )

        response = self.client.post(
            f"/api/articles/{article.id}/approve/"
        )

        article.refresh_from_db()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertTrue(
            article.approved
        )

        mock_post.assert_called_once()

    def test_approved_articles_endpoint(
        self
    ):
        """Verify that only approved articles are returned."""

        Article.objects.create(
                title="Approved",
                content="Visible",
                author=self.journalist,
                approved=True,
            )

        Article.objects.create(
                title="Draft",
                content="Hidden",
                author=self.journalist,
                approved=False,
            )

        self.client.force_authenticate(
            user=self.journalist
        )

        response = self.client.get(
            "/api/articles/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(response.data),
            1,
        )

        self.assertEqual(
            response.data[0]["title"],
            "Approved",
        )

    def test_reader_only_sees_subscribed_articles(
        self
    ):
        """Reader only sees subscribed content."""

        journalist_two = (
            CustomUser.objects.create_user(
                username="journalist_two",
                password="testpass123",
                role="journalist",
            )
        )

        reader = (
            CustomUser.objects.create_user(
                username="reader",
                password="testpass123",
                role="reader",
            )
        )

        reader.subscribed_journalists.add(
            self.journalist
        )

        Article.objects.create(
                title="Subscribed Article",
                content="Visible",
                author=self.journalist,
                approved=True,
        )

        Article.objects.create(
                title="Other Article",
                content="Hidden",
                author=journalist_two,
                approved=True,
        )

        self.client.force_authenticate(
            user=reader
        )

        response = self.client.get(
            "/api/articles/subscribed/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(response.data),
            1,
        )

        self.assertEqual(
            response.data[0]["title"],
            "Subscribed Article",
        )

    def test_editor_can_delete_article(
        self
    ):
        """Editor can delete articles."""

        editor = (
            CustomUser.objects.create_user(
                username="editor_delete",
                password="testpass123",
                role="editor",
            )
        )

        article = (
            Article.objects.create(
                title="Delete Me",
                content="Remove this article",
                author=self.journalist,
            )
        )

        self.client.force_authenticate(
            user=editor
        )

        response = self.client.delete(
            f"/api/articles/{article.id}/manage/"
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        self.assertFalse(
            Article.objects.filter(
                id=article.id
            ).exists()
        )

    def test_newsletter_can_contain_articles(
        self
    ):
        """Newsletter stores articles."""

        article = (
            Article.objects.create(
                title="Newsletter Article",
                content="Newsletter content",
                author=self.journalist,
            )
        )

        newsletter = (
            Newsletter.objects.create(
                title="Weekly News",
                description="Test newsletter",
                author=self.journalist,
            )
        )

        newsletter.articles.add(
            article
        )

        self.assertEqual(
            newsletter.articles.count(),
            1,
        )

        self.assertEqual(
            newsletter.articles.first(),
            article,
        )


class RegistrationTests(TestCase):
    """Check email validation through the public registration page."""

    def setUp(self):
        """Create an existing account and otherwise valid registration data."""
        CustomUser.objects.create_user(
            username="existing_reader",
            email="existing@example.com",
            password="Existing-account-password-42!",
            role="reader",
        )
        self.registration_data = {
            "username": "new_reader",
            "email": "new@example.com",
            "role": "reader",
            "password1": "New-account-password-42!",
            "password2": "New-account-password-42!",
        }

    def test_registration_rejects_missing_email(self):
        """An account must have an email address for subscriptions."""
        self.registration_data["email"] = ""
        response = self.client.post(reverse("register"), self.registration_data)

        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["form"].errors)
        self.assertFalse(CustomUser.objects.filter(username="new_reader").exists())

    def test_registration_rejects_existing_email_ignoring_case(self):
        """Changing capitalisation must not allow a duplicate email address."""
        emails = ("existing@example.com", "EXISTING@EXAMPLE.COM")
        for index, email in enumerate(emails):
            with self.subTest(email=email):
                data = dict(
                    self.registration_data,
                    username=f"new_reader_{index}",
                    email=email,
                )
                response = self.client.post(reverse("register"), data)

                self.assertEqual(response.status_code, 200)
                self.assertIn("email", response.context["form"].errors)
                self.assertContains(response, 'class="message-warning"')
                self.assertContains(response, 'id="id_email_error"')
                self.assertContains(
                    response, "This email address is already registered.", count=1
                )
                self.assertNotContains(
                    response,
                    "<li>This email address is already registered.</li>",
                )
                self.assertFalse(
                    CustomUser.objects.filter(username=data["username"]).exists()
                )

    def test_registration_accepts_unique_email(self):
        """A valid new email must still allow registration and role assignment."""
        response = self.client.post(reverse("register"), self.registration_data)

        self.assertRedirects(
            response, reverse("login"), fetch_redirect_response=False
        )
        account = CustomUser.objects.get(username="new_reader")
        self.assertEqual(account.email, "new@example.com")
        self.assertEqual(account.role, "reader")
        self.assertTrue(account.groups.filter(name="Reader").exists())

    def test_live_email_check_returns_only_registration_status(self):
        """Check one address, case-insensitively, without exposing account data."""
        for email, registered in (
            ("existing@example.com", True),
            (" EXISTING@EXAMPLE.COM ", True),
            ("unused@example.com", False),
        ):
            with self.subTest(email=email):
                response = self.client.post(
                    reverse("check_registration_email"), {"email": email}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"registered": registered})
                self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_live_email_check_rejects_invalid_input(self):
        """Malformed or missing addresses must not be queried as accounts."""
        for email in ("", "not-an-email", "a" * 255 + "@example.com"):
            with self.subTest(email=email):
                response = self.client.post(
                    reverse("check_registration_email"), {"email": email}
                )
                self.assertEqual(response.status_code, 400)
                self.assertNotIn("registered", response.json())

    def test_live_email_check_requires_post(self):
        """Email addresses should be sent in the body, not in GET URLs."""
        response = self.client.get(reverse("check_registration_email"))
        self.assertEqual(response.status_code, 405)

    def test_live_email_check_requires_csrf_token(self):
        """The live check uses the registration form's CSRF protection."""
        client = Client(enforce_csrf_checks=True)
        url = reverse("check_registration_email")
        response = client.post(url, {"email": "existing@example.com"})
        self.assertEqual(response.status_code, 403)

        page = client.get(reverse("register"))
        token = page.cookies["csrftoken"].value
        response = client.post(
            url,
            {"email": "existing@example.com"},
            HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"registered": True})


class ArticleReadingTests(TestCase):
    """Check article navigation, readable content, and publication restrictions."""

    @classmethod
    def setUpTestData(cls):
        """Create published, independent, and pending articles."""
        cls.author = CustomUser.objects.create_user(
            username="reading_journalist", role="journalist"
        )
        cls.reader = CustomUser.objects.create_user(
            username="reading_reader", role="reader"
        )
        publisher = Publisher.objects.create(
            name="Reading Times", description="A test publication."
        )
        cls.published = Article.objects.create(
            title="Published reading test",
            content="First paragraph.\n\nSecond paragraph.",
            author=cls.author,
            publisher=publisher,
            approved=True,
        )
        cls.independent = Article.objects.create(
            title="Independent reading test",
            content="Independent article content.",
            author=cls.author,
            approved=True,
        )
        cls.pending = Article.objects.create(
            title="Private pending reading test",
            content="This draft must not be exposed.",
            author=cls.author,
        )

    def test_article_list_links_to_published_articles(self):
        """Readers can navigate from the article list to a complete article."""
        response = self.client.get(reverse("articles"))
        self.assertContains(
            response,
            f'href="{reverse("article_detail", args=[self.published.pk])}"',
        )
        self.assertNotContains(response, self.pending.title)

    def test_guests_and_readers_can_read_published_article(self):
        """Show complete content and metadata, with navigation back to the list."""
        for signed_in in (False, True):
            with self.subTest(signed_in=signed_in):
                if signed_in:
                    self.client.force_login(self.reader)
                response = self.client.get(
                    reverse("article_detail", args=[self.published.pk])
                )
                self.assertTemplateUsed(response, "news/article_detail.html")
                self.assertContains(response, self.published.title)
                self.assertContains(response, self.author.username)
                self.assertContains(response, "Reading Times")
                self.assertContains(response, "Published:")
                self.assertContains(response, "<p>First paragraph.</p>", html=True)
                self.assertContains(response, "<p>Second paragraph.</p>", html=True)
                self.assertContains(response, f'href="{reverse("articles")}"')

    def test_independent_article_has_no_publisher_requirement(self):
        """Articles without a publisher remain readable."""
        response = self.client.get(
            reverse("article_detail", args=[self.independent.pk])
        )
        self.assertContains(response, "Independent article")
        self.assertContains(response, self.independent.content)

    def test_pending_and_missing_articles_return_404(self):
        """Direct URLs must not disclose pending articles to guests or readers."""
        for signed_in in (False, True):
            if signed_in:
                self.client.force_login(self.reader)
            for article_id in (self.pending.pk, self.pending.pk + 10000):
                with self.subTest(signed_in=signed_in, article_id=article_id):
                    response = self.client.get(
                        reverse("article_detail", args=[article_id])
                    )
                    self.assertEqual(response.status_code, 404)
                    self.assertNotContains(
                        response, self.pending.content, status_code=404
                    )

    def test_article_content_is_escaped(self):
        """Formatting article paragraphs must not execute stored HTML."""
        Article.objects.filter(pk=self.published.pk).update(
            content="<script>alert('article');</script>"
        )
        response = self.client.get(
            reverse("article_detail", args=[self.published.pk])
        )
        self.assertNotContains(response, "<script>alert(")
        self.assertContains(response, "&lt;script&gt;")


class NewsletterReadingTests(TestCase):
    """Check newsletter reading, navigation, and filtering of pending content."""

    @classmethod
    def setUpTestData(cls):
        """Include a pending article to exercise the public visibility boundary."""
        cls.author = CustomUser.objects.create_user(
            username="newsletter_author", role="journalist"
        )
        cls.reader = CustomUser.objects.create_user(
            username="newsletter_reader", role="reader"
        )
        cls.approved = Article.objects.create(
            title="Approved newsletter article",
            content="Published article body.",
            author=cls.author,
            approved=True,
        )
        cls.pending = Article.objects.create(
            title="Pending newsletter secret",
            content="Unpublished article body.",
            author=cls.author,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Weekly reading test",
            description="First newsletter paragraph.\n\nSecond newsletter paragraph.",
            author=cls.author,
        )
        cls.newsletter.articles.add(cls.approved, cls.pending)

    def test_newsletter_list_links_and_counts_only_approved_articles(self):
        """The list links to a newsletter and counts the articles readers can see."""
        response = self.client.get(reverse("newsletters"))
        self.assertContains(
            response,
            f'href="{reverse("newsletter_detail", args=[self.newsletter.pk])}"',
        )
        listed = response.context["newsletters"].get(pk=self.newsletter.pk)
        self.assertEqual(listed.approved_article_count, 1)

    def test_guests_and_readers_can_read_newsletter_without_pending_content(self):
        """Readers can open included approved articles without seeing drafts."""
        for signed_in in (False, True):
            with self.subTest(signed_in=signed_in):
                if signed_in:
                    self.client.force_login(self.reader)
                response = self.client.get(
                    reverse("newsletter_detail", args=[self.newsletter.pk])
                )
                self.assertTemplateUsed(response, "news/newsletter_detail.html")
                self.assertContains(response, self.newsletter.title)
                self.assertContains(response, self.author.username)
                self.assertContains(response, "Created:")
                self.assertContains(
                    response, "<p>First newsletter paragraph.</p>", html=True
                )
                self.assertContains(
                    response, "<p>Second newsletter paragraph.</p>", html=True
                )
                self.assertContains(
                    response,
                    f'href="{reverse("article_detail", args=[self.approved.pk])}"',
                )
                self.assertContains(response, f'href="{reverse("newsletters")}"')
                self.assertNotContains(response, self.pending.title)
                self.assertNotContains(response, self.pending.content)
                self.assertNotContains(
                    response,
                    f'href="{reverse("article_detail", args=[self.pending.pk])}"',
                )

    def test_empty_and_pending_only_newsletters_show_empty_message(self):
        """A newsletter without published articles must not expose pending ones."""
        newsletter = Newsletter.objects.create(
            title="Waiting for articles", description="Empty test.", author=self.author
        )
        for pending_only in (False, True):
            with self.subTest(pending_only=pending_only):
                if pending_only:
                    newsletter.articles.add(self.pending)
                response = self.client.get(
                    reverse("newsletter_detail", args=[newsletter.pk])
                )
                self.assertContains(
                    response,
                    "No approved articles are available in this newsletter yet.",
                )
                self.assertNotContains(response, self.pending.title)

    def test_missing_newsletter_returns_404(self):
        """An unknown newsletter must return a normal not-found response."""
        response = self.client.get(
            reverse("newsletter_detail", args=[self.newsletter.pk + 10000])
        )
        self.assertEqual(response.status_code, 404)

    def test_newsletter_description_is_escaped(self):
        """Paragraph formatting must not execute HTML from the description."""
        Newsletter.objects.filter(pk=self.newsletter.pk).update(
            description="<script>alert('newsletter');</script>"
        )
        response = self.client.get(
            reverse("newsletter_detail", args=[self.newsletter.pk])
        )
        self.assertNotContains(response, "<script>alert(")
        self.assertContains(response, "&lt;script&gt;")


class SubscriptionTests(TestCase):
    """Exercise reader subscription controls, isolation, and API integration."""

    @classmethod
    def setUpTestData(cls):
        """Create two readers and both subscribed and unrelated article sources."""
        cls.reader = CustomUser.objects.create_user(
            username="subscriber", role="reader"
        )
        cls.other_reader = CustomUser.objects.create_user(
            username="other_subscriber", role="reader"
        )
        cls.journalist = CustomUser.objects.create_user(
            username="subscription_journalist", role="journalist"
        )
        cls.other_journalist = CustomUser.objects.create_user(
            username="unrelated_journalist", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="subscription_editor", role="editor"
        )
        cls.publisher = Publisher.objects.create(
            name="Subscription Times", description="Subscription test publisher."
        )
        cls.other_publisher = Publisher.objects.create(
            name="Unrelated Times", description="Unrelated test publisher."
        )
        cls.article = Article.objects.create(
            title="Subscribed and approved",
            content="Visible subscribed article.",
            author=cls.journalist,
            publisher=cls.publisher,
            approved=True,
        )
        Article.objects.create(
            title="Subscribed but pending",
            content="Pending subscribed article.",
            author=cls.journalist,
            publisher=cls.publisher,
        )
        Article.objects.create(
            title="Unrelated approved article",
            content="Another source.",
            author=cls.other_journalist,
            publisher=cls.other_publisher,
            approved=True,
        )
        cls.targets = (
            (
                "publisher_subscription", "publishers",
                "subscribed_publishers", cls.publisher,
            ),
            (
                "journalist_subscription", "journalists",
                "subscribed_journalists", cls.journalist,
            ),
        )

    def test_reader_can_subscribe_and_unsubscribe_without_affecting_others(self):
        """Explicit actions are idempotent and always affect the signed-in reader."""
        self.client.force_login(self.reader)
        for route, listing, relation, source in self.targets:
            with self.subTest(source=str(source)):
                url = reverse(route, args=[source.pk])
                subscriptions = getattr(self.reader, relation)
                for _ in range(2):
                    response = self.client.post(
                        url,
                        {"action": "subscribe", "user_id": self.other_reader.pk},
                    )
                    self.assertRedirects(
                        response, reverse(listing), fetch_redirect_response=False
                    )
                    self.assertEqual(subscriptions.filter(pk=source.pk).count(), 1)
                    self.assertFalse(getattr(self.other_reader, relation).exists())

                page = self.client.get(reverse(listing))
                self.assertContains(page, f'aria-label="Unsubscribe from {source}"')
                for _ in range(2):
                    response = self.client.post(url, {"action": "unsubscribe"})
                    self.assertRedirects(
                        response, reverse(listing), fetch_redirect_response=False
                    )
                    self.assertFalse(subscriptions.filter(pk=source.pk).exists())

                page = self.client.get(reverse(listing))
                self.assertContains(page, f'aria-label="Subscribe to {source}"')

    def test_controls_are_only_visible_to_readers(self):
        """Public listings remain readable without exposing other roles' controls."""
        for user in (None, self.reader, self.journalist, self.editor):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for listing in ("publishers", "journalists"):
                with self.subTest(user=user, listing=listing):
                    response = self.client.get(reverse(listing))
                    self.assertEqual(response.status_code, 200)
                    if user == self.reader:
                        self.assertContains(response, 'value="subscribe"')
                    else:
                        self.assertNotContains(response, 'name="action"')

    def test_non_readers_cannot_change_subscriptions(self):
        """Hiding buttons must be backed by server-side role checks."""
        for user in (None, self.journalist, self.editor):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for route, _, _, source in self.targets:
                with self.subTest(user=user, source=str(source)):
                    response = self.client.post(
                        reverse(route, args=[source.pk]), {"action": "subscribe"}
                    )
                    if user is None:
                        self.assertEqual(response.status_code, 302)
                        self.assertTrue(response.url.startswith(reverse("login")))
                    else:
                        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.reader.subscribed_publishers.exists())
        self.assertFalse(self.reader.subscribed_journalists.exists())
        self.assertFalse(self.journalist.subscribed_publishers.exists())
        self.assertFalse(self.editor.subscribed_journalists.exists())

    def test_invalid_actions_methods_and_targets_do_not_change_subscriptions(self):
        """Reject accidental GETs, unknown actions, and non-journalist targets."""
        self.client.force_login(self.reader)
        for route, _, relation, source in self.targets:
            with self.subTest(source=str(source)):
                url = reverse(route, args=[source.pk])
                self.assertEqual(self.client.get(url).status_code, 405)
                for data in ({}, {"action": "toggle"}):
                    self.assertEqual(self.client.post(url, data).status_code, 400)
                response = self.client.post(
                    reverse(route, args=[source.pk + 10000]),
                    {"action": "subscribe"},
                )
                self.assertEqual(response.status_code, 404)
                self.assertFalse(getattr(self.reader, relation).exists())
        response = self.client.post(
            reverse("journalist_subscription", args=[self.other_reader.pk]),
            {"action": "subscribe"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertFalse(self.reader.subscribed_journalists.exists())

    def test_subscription_changes_require_csrf(self):
        """Subscription forms must send a valid CSRF token."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.reader)
        for route, listing, relation, source in self.targets:
            with self.subTest(source=str(source)):
                url = reverse(route, args=[source.pk])
                response = client.post(url, {"action": "subscribe"})
                self.assertEqual(response.status_code, 403)
                self.assertFalse(getattr(self.reader, relation).exists())

                page = client.get(reverse(listing))
                token = page.cookies["csrftoken"].value
                response = client.post(
                    url, {"action": "subscribe"}, HTTP_X_CSRFTOKEN=token
                )
                self.assertEqual(response.status_code, 302)
                self.assertTrue(getattr(self.reader, relation).exists())

    def test_web_subscriptions_update_the_subscribed_api_feed(self):
        """Overlapping subscriptions return approved content once and track removals."""
        self.client.force_login(self.reader)
        api = APIClient()
        api.force_authenticate(user=self.reader)
        endpoint = reverse("api_subscribed_articles")
        self.assertEqual(api.get(endpoint).data, [])

        for route, _, _, source in self.targets:
            self.client.post(reverse(route, args=[source.pk]), {"action": "subscribe"})
            self.assertEqual(
                [article["id"] for article in api.get(endpoint).data],
                [self.article.pk],
            )

        for index, (route, _, _, source) in enumerate(self.targets):
            self.client.post(
                reverse(route, args=[source.pk]), {"action": "unsubscribe"}
            )
            expected = [self.article.pk] if index == 0 else []
            self.assertEqual(
                [article["id"] for article in api.get(endpoint).data], expected
            )

    def test_journalist_published_count_excludes_pending_articles(self):
        """Show a real published count using the model's articles relationship."""
        response = self.client.get(reverse("journalists"))
        journalist = response.context["journalists"].get(pk=self.journalist.pk)
        self.assertEqual(journalist.published_article_count, 1)

    def test_my_subscriptions_requires_reader_and_shows_empty_groups(self):
        """Only readers get the personal page and navigation link."""
        url = reverse("my_subscriptions")
        response = self.client.get(url)
        self.assertRedirects(
            response,
            f'{reverse("login")}?next={url}',
            fetch_redirect_response=False,
        )
        for user in (self.journalist, self.editor):
            with self.subTest(user=user):
                self.client.force_login(user)
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertNotContains(
                    self.client.get(reverse("home")), f'href="{url}"'
                )

        self.client.force_login(self.reader)
        response = self.client.get(url)
        self.assertTemplateUsed(response, "news/my_subscriptions.html")
        self.assertContains(response, f'href="{url}"')
        self.assertContains(response, "Subscribed publishers")
        self.assertContains(response, "Subscribed journalists")
        self.assertContains(response, "You are not subscribed to any publishers yet.")
        self.assertContains(response, "You are not subscribed to any journalists yet.")
        self.assertContains(response, f'href="{reverse("publishers")}"')
        self.assertContains(response, f'href="{reverse("journalists")}"')

    def test_my_subscriptions_only_shows_current_readers_sources(self):
        """A reader cannot request another reader's subscriptions through query data."""
        self.reader.subscribed_publishers.add(self.publisher)
        self.reader.subscribed_journalists.add(self.journalist)
        self.other_reader.subscribed_publishers.add(self.other_publisher)
        self.other_reader.subscribed_journalists.add(self.other_journalist)
        self.client.force_login(self.reader)

        response = self.client.get(
            reverse("my_subscriptions"), {"user_id": self.other_reader.pk}
        )
        self.assertContains(response, self.publisher.name)
        self.assertContains(response, self.journalist.username)
        self.assertNotContains(response, self.other_publisher.name)
        self.assertNotContains(response, self.other_journalist.username)
        self.assertEqual(list(response.context["publishers"]), [self.publisher])
        self.assertEqual(list(response.context["journalists"]), [self.journalist])

        self.client.force_login(self.other_reader)
        response = self.client.get(reverse("my_subscriptions"))
        self.assertContains(response, self.other_publisher.name)
        self.assertContains(response, self.other_journalist.username)
        self.assertNotContains(response, self.publisher.name)
        self.assertNotContains(response, self.journalist.username)

    def test_unsubscribe_from_personal_page_returns_there_and_preserves_others(self):
        """Removing a source refreshes the personal page without changing others."""
        self.client.force_login(self.reader)
        for route, _, relation, source in self.targets:
            with self.subTest(source=str(source)):
                getattr(self.reader, relation).add(source)
                getattr(self.other_reader, relation).add(source)
                response = self.client.post(
                    reverse(route, args=[source.pk]),
                    {"action": "unsubscribe", "return_to": "my_subscriptions"},
                )
                self.assertRedirects(
                    response,
                    reverse("my_subscriptions"),
                    fetch_redirect_response=False,
                )
                self.assertFalse(getattr(self.reader, relation).exists())
                self.assertTrue(getattr(self.other_reader, relation).exists())
                page = self.client.get(reverse("my_subscriptions"))
                self.assertNotContains(page, f'<h3>{source}</h3>', html=True)

    def test_subscription_return_destination_is_whitelisted(self):
        """Untrusted return values cannot redirect a reader to another website."""
        self.client.force_login(self.reader)
        for route, listing, _, source in self.targets:
            with self.subTest(source=str(source)):
                response = self.client.post(
                    reverse(route, args=[source.pk]),
                    {"action": "subscribe", "return_to": "https://example.com/"},
                )
                self.assertRedirects(
                    response, reverse(listing), fetch_redirect_response=False
                )


class NewsletterCreationTests(TestCase):
    """Verify journalist newsletter creation and preserve editor access."""

    @classmethod
    def setUpTestData(cls):
        """Create allowed and denied roles and approved/pending article choices."""
        cls.journalist = CustomUser.objects.create_user(
            username="newsletter_creator", role="journalist"
        )
        cls.other_journalist = CustomUser.objects.create_user(
            username="other_newsletter_author", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="newsletter_creation_editor", role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="newsletter_creation_reader", role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="newsletter_creation_admin", password="Test-admin-pass-42!"
        )
        cls.approved = Article.objects.create(
            title="Approved newsletter choice", content="Ready to include.",
            author=cls.journalist, approved=True,
        )
        cls.other_approved = Article.objects.create(
            title="Another approved newsletter choice", content="Also ready.",
            author=cls.other_journalist, approved=True,
        )
        cls.pending = Article.objects.create(
            title="Pending newsletter choice", content="Not ready.",
            author=cls.journalist,
        )

    def test_journalists_editors_and_admins_can_create_newsletters(self):
        """Create a curated newsletter and ignore attempts to spoof its author."""
        for user in (self.journalist, self.editor, self.admin):
            with self.subTest(role=user.role, username=user.username):
                self.client.force_login(user)
                title = f"Newsletter by {user.username}"
                response = self.client.post(
                    reverse("create_newsletter"),
                    {
                        "title": title,
                        "description": "A selection of approved reporting.",
                        "articles": [self.approved.pk, self.other_approved.pk],
                        "author": self.reader.pk,
                    },
                )
                self.assertRedirects(
                    response, reverse("newsletters"), fetch_redirect_response=False
                )
                newsletter = Newsletter.objects.get(title=title)
                self.assertEqual(newsletter.author, user)
                self.assertSetEqual(
                    set(newsletter.articles.values_list("pk", flat=True)),
                    {self.approved.pk, self.other_approved.pk},
                )

    def test_creation_form_and_navigation_are_available_to_allowed_roles(self):
        """The form offers approved articles and a visible navigation link."""
        url = reverse("create_newsletter")
        for user in (self.journalist, self.editor):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(url)
                self.assertTemplateUsed(response, "news/create_newsletter.html")
                self.assertContains(response, f'href="{url}"', count=1)
                self.assertContains(response, self.approved.title)
                self.assertContains(response, self.other_approved.title)
                self.assertNotContains(response, self.pending.title)

    def test_readers_and_guests_cannot_create_newsletters(self):
        """Direct GET and POST requests enforce authentication and role access."""
        url = reverse("create_newsletter")
        for signed_in in (False, True):
            self.client.logout()
            if signed_in:
                self.client.force_login(self.reader)
            for method in ("get", "post"):
                with self.subTest(signed_in=signed_in, method=method):
                    response = getattr(self.client, method)(url)
                    if signed_in:
                        self.assertEqual(response.status_code, 403)
                    else:
                        self.assertRedirects(
                            response,
                            f'{reverse("login")}?next={url}',
                            fetch_redirect_response=False,
                        )
            self.assertNotContains(
                self.client.get(reverse("home")), f'href="{url}"'
            )
        self.assertFalse(Newsletter.objects.exists())

    def test_pending_article_cannot_be_submitted_by_id(self):
        """Hiding draft options is backed by server-side form validation."""
        self.client.force_login(self.journalist)
        response = self.client.post(
            reverse("create_newsletter"),
            {
                "title": "Invalid newsletter selection",
                "description": "A tampered article selection.",
                "articles": [self.approved.pk, self.pending.pk],
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("articles", response.context["form"].errors)
        self.assertFalse(Newsletter.objects.exists())


class NewsletterEditingTests(TestCase):
    """Exercise newsletter editing, ownership, and approved article selection."""

    @classmethod
    def setUpTestData(cls):
        """Create two authors and newsletters with different ownership."""
        cls.author = CustomUser.objects.create_user(
            username="newsletter_edit_author", role="journalist"
        )
        cls.other_author = CustomUser.objects.create_user(
            username="newsletter_edit_other", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="newsletter_edit_editor", role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="newsletter_edit_reader", role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="newsletter_edit_admin", password="Test-admin-pass-42!"
        )
        cls.original_article = Article.objects.create(
            title="Original approved selection", content="Original content.",
            author=cls.author, approved=True,
        )
        cls.replacement_article = Article.objects.create(
            title="Replacement approved selection", content="Replacement content.",
            author=cls.other_author, approved=True,
        )
        cls.pending = Article.objects.create(
            title="Pending edit selection", content="Pending content.",
            author=cls.author,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Original newsletter", description="Original description.",
            author=cls.author,
        )
        cls.newsletter.articles.add(cls.original_article)
        cls.other_newsletter = Newsletter.objects.create(
            title="Other author's newsletter", description="Other description.",
            author=cls.other_author,
        )
        cls.other_newsletter.articles.add(cls.original_article)
        cls.edit_data = {
            "title": "Updated newsletter",
            "description": "Updated description.",
            "articles": [cls.replacement_article.pk],
            "author": cls.reader.pk,
        }

    def test_author_can_edit_prefilled_newsletter_and_article_selection(self):
        """Save changed fields and selections without accepting a forged author."""
        self.client.force_login(self.author)
        url = reverse("update_newsletter", args=[self.newsletter.pk])
        response = self.client.get(url)
        self.assertTemplateUsed(response, "news/update_newsletter.html")
        self.assertEqual(
            response.context["form"].initial["title"], self.newsletter.title
        )
        self.assertContains(response, self.original_article.title)
        self.assertContains(response, self.replacement_article.title)
        self.assertNotContains(response, self.pending.title)
        self.assertEqual(
            list(response.context["form"].initial["articles"]),
            [self.original_article],
        )

        response = self.client.post(url, self.edit_data)
        self.assertRedirects(
            response,
            reverse("newsletter_detail", args=[self.newsletter.pk]),
            fetch_redirect_response=False,
        )
        self.newsletter.refresh_from_db()
        self.assertEqual(self.newsletter.title, "Updated newsletter")
        self.assertEqual(self.newsletter.description, "Updated description.")
        self.assertEqual(self.newsletter.author, self.author)
        self.assertEqual(
            list(self.newsletter.articles.all()), [self.replacement_article]
        )
        self.other_newsletter.refresh_from_db()
        self.assertEqual(self.other_newsletter.title, "Other author's newsletter")

    def test_editor_and_admin_can_edit_another_authors_newsletter(self):
        """Editorial edits preserve the newsletter's original author."""
        for user in (self.editor, self.admin):
            with self.subTest(user=user.username):
                self.client.force_login(user)
                response = self.client.post(
                    reverse("update_newsletter", args=[self.other_newsletter.pk]),
                    dict(self.edit_data, title=f"Edited by {user.username}"),
                )
                self.assertRedirects(
                    response,
                    reverse("newsletter_detail", args=[self.other_newsletter.pk]),
                    fetch_redirect_response=False,
                )
                self.other_newsletter.refresh_from_db()
                self.assertEqual(self.other_newsletter.author, self.other_author)
                self.assertEqual(
                    self.other_newsletter.title, f"Edited by {user.username}"
                )
                self.assertEqual(
                    list(self.other_newsletter.articles.all()),
                    [self.replacement_article],
                )

    def test_guests_readers_and_other_journalists_cannot_edit(self):
        """Direct GET and POST URLs enforce login, role, and ownership checks."""
        url = reverse("update_newsletter", args=[self.newsletter.pk])
        for user in (None, self.reader, self.other_author):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for method in ("get", "post"):
                with self.subTest(user=user, method=method):
                    response = (
                        self.client.get(url)
                        if method == "get"
                        else self.client.post(url, self.edit_data)
                    )
                    if user is None:
                        self.assertRedirects(
                            response,
                            f'{reverse("login")}?next={url}',
                            fetch_redirect_response=False,
                        )
                    else:
                        self.assertEqual(response.status_code, 403)
        self.newsletter.refresh_from_db()
        self.assertEqual(self.newsletter.title, "Original newsletter")
        self.assertEqual(self.newsletter.author, self.author)
        self.assertEqual(
            list(self.newsletter.articles.all()), [self.original_article]
        )

    def test_missing_newsletter_edit_returns_404(self):
        """Unknown newsletter IDs fail without creating a new newsletter."""
        self.client.force_login(self.author)
        response = self.client.get(
            reverse("update_newsletter", args=[self.other_newsletter.pk + 10000])
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Newsletter.objects.count(), 2)

    def test_pending_article_cannot_be_added_during_edit(self):
        """Invalid selections must not save any of the submitted changes."""
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("update_newsletter", args=[self.newsletter.pk]),
            dict(
                self.edit_data,
                articles=[self.replacement_article.pk, self.pending.pk],
            ),
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("articles", response.context["form"].errors)
        self.newsletter.refresh_from_db()
        self.assertEqual(self.newsletter.title, "Original newsletter")
        self.assertEqual(self.newsletter.description, "Original description.")
        self.assertEqual(
            list(self.newsletter.articles.all()), [self.original_article]
        )

    def test_edit_buttons_match_permissions_on_list_and_detail(self):
        """Only owners and editorial users see each newsletter's Edit button."""
        cases = (
            (None, ()),
            (self.reader, ()),
            (self.author, (self.newsletter.pk,)),
            (self.other_author, (self.other_newsletter.pk,)),
            (self.editor, (self.newsletter.pk, self.other_newsletter.pk)),
            (self.admin, (self.newsletter.pk, self.other_newsletter.pk)),
        )
        for user, editable_ids in cases:
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            listing = self.client.get(reverse("newsletters"))
            for newsletter in (self.newsletter, self.other_newsletter):
                with self.subTest(user=user, newsletter=newsletter.pk):
                    detail = self.client.get(
                        reverse("newsletter_detail", args=[newsletter.pk])
                    )
                    link = (
                        f'href="{reverse("update_newsletter", args=[newsletter.pk])}"'
                    )
                    for response in (listing, detail):
                        if newsletter.pk in editable_ids:
                            self.assertContains(response, link, count=1)
                        else:
                            self.assertNotContains(response, link)

    def test_newsletter_edits_require_csrf_token(self):
        """Protect newsletter changes while accepting the real form's token."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        url = reverse("update_newsletter", args=[self.newsletter.pk])
        response = client.post(url, self.edit_data)
        self.assertEqual(response.status_code, 403)
        self.newsletter.refresh_from_db()
        self.assertEqual(self.newsletter.title, "Original newsletter")

        page = client.get(url)
        response = client.post(
            url, self.edit_data,
            HTTP_X_CSRFTOKEN=page.cookies["csrftoken"].value,
        )
        self.assertEqual(response.status_code, 302)
        self.newsletter.refresh_from_db()
        self.assertEqual(self.newsletter.title, "Updated newsletter")


class NewsletterDeletionTests(TestCase):
    """Verify ownership, confirmation, and article preservation during deletion."""

    @classmethod
    def setUpTestData(cls):
        """Use shared articles to detect any unintended cascading deletion."""
        cls.author = CustomUser.objects.create_user(
            username="newsletter_delete_author", role="journalist"
        )
        cls.other_author = CustomUser.objects.create_user(
            username="newsletter_delete_other", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="newsletter_delete_editor", role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="newsletter_delete_reader", role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="newsletter_delete_admin", password="Test-admin-pass-42!"
        )
        cls.article = Article.objects.create(
            title="Article retained after newsletter deletion",
            content="This article must survive.",
            author=cls.author,
            approved=True,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Newsletter to remove", description="Deletion test.",
            author=cls.author,
        )
        cls.other_newsletter = Newsletter.objects.create(
            title="Newsletter to retain", description="Unrelated newsletter.",
            author=cls.other_author,
        )
        cls.newsletter.articles.add(cls.article)
        cls.other_newsletter.articles.add(cls.article)

    def test_author_gets_confirmation_then_can_delete_own_newsletter(self):
        """GET is non-destructive; confirmed POST deletes only the newsletter."""
        self.client.force_login(self.author)
        url = reverse("delete_newsletter", args=[self.newsletter.pk])
        response = self.client.get(url)
        self.assertTemplateUsed(response, "news/delete_newsletter.html")
        self.assertContains(response, self.newsletter.title)
        self.assertContains(response, "The included articles will remain available.")
        self.assertContains(response, 'method="post"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(
            response,
            f'href="{reverse("newsletter_detail", args=[self.newsletter.pk])}"',
        )
        self.assertTrue(Newsletter.objects.filter(pk=self.newsletter.pk).exists())

        response = self.client.post(url, follow=True)
        self.assertRedirects(response, reverse("newsletters"))
        self.assertContains(response, "Newsletter deleted successfully.")
        self.assertFalse(Newsletter.objects.filter(pk=self.newsletter.pk).exists())
        self.assertTrue(Article.objects.filter(pk=self.article.pk).exists())
        self.assertTrue(
            self.other_newsletter.articles.filter(pk=self.article.pk).exists()
        )

    def test_editor_and_admin_can_delete_other_authors_newsletters(self):
        """Editorial accounts can delete newsletters while retaining articles."""
        for user in (self.editor, self.admin):
            with self.subTest(user=user.username):
                newsletter = Newsletter.objects.create(
                    title=f"Remove for {user.username}", description="Test.",
                    author=self.other_author,
                )
                newsletter.articles.add(self.article)
                self.client.force_login(user)
                url = reverse("delete_newsletter", args=[newsletter.pk])
                self.assertEqual(self.client.get(url).status_code, 200)
                response = self.client.post(url)
                self.assertRedirects(
                    response, reverse("newsletters"), fetch_redirect_response=False
                )
                self.assertFalse(Newsletter.objects.filter(pk=newsletter.pk).exists())
                self.assertTrue(Article.objects.filter(pk=self.article.pk).exists())

    def test_guests_readers_and_other_journalists_cannot_delete(self):
        """The confirmation and POST URL both enforce ownership and role checks."""
        url = reverse("delete_newsletter", args=[self.newsletter.pk])
        for user in (None, self.reader, self.other_author):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for method in ("get", "post"):
                with self.subTest(user=user, method=method):
                    response = getattr(self.client, method)(url)
                    if user is None:
                        self.assertRedirects(
                            response,
                            f'{reverse("login")}?next={url}',
                            fetch_redirect_response=False,
                        )
                    else:
                        self.assertEqual(response.status_code, 403)
        self.assertTrue(Newsletter.objects.filter(pk=self.newsletter.pk).exists())
        self.assertTrue(self.newsletter.articles.filter(pk=self.article.pk).exists())

    def test_delete_buttons_match_permissions_on_list_and_detail(self):
        """Only owners and editorial users receive newsletter Delete links."""
        cases = (
            (None, ()),
            (self.reader, ()),
            (self.author, (self.newsletter.pk,)),
            (self.other_author, (self.other_newsletter.pk,)),
            (self.editor, (self.newsletter.pk, self.other_newsletter.pk)),
            (self.admin, (self.newsletter.pk, self.other_newsletter.pk)),
        )
        for user, deletable_ids in cases:
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            listing = self.client.get(reverse("newsletters"))
            for newsletter in (self.newsletter, self.other_newsletter):
                with self.subTest(user=user, newsletter=newsletter.pk):
                    detail = self.client.get(
                        reverse("newsletter_detail", args=[newsletter.pk])
                    )
                    link = (
                        f'href="{reverse("delete_newsletter", args=[newsletter.pk])}"'
                    )
                    for response in (listing, detail):
                        if newsletter.pk in deletable_ids:
                            self.assertContains(response, link, count=1)
                        else:
                            self.assertNotContains(response, link)

    def test_newsletter_deletion_requires_csrf(self):
        """Reject unprotected requests and accept the confirmation form's token."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        url = reverse("delete_newsletter", args=[self.newsletter.pk])
        self.assertEqual(client.post(url).status_code, 403)
        self.assertTrue(Newsletter.objects.filter(pk=self.newsletter.pk).exists())

        page = client.get(url)
        response = client.post(
            url, HTTP_X_CSRFTOKEN=page.cookies["csrftoken"].value
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Newsletter.objects.filter(pk=self.newsletter.pk).exists())
        self.assertTrue(Article.objects.filter(pk=self.article.pk).exists())

    def test_other_http_methods_cannot_delete_a_newsletter(self):
        """Changes require the confirmation form's POST method."""
        self.client.force_login(self.author)
        url = reverse("delete_newsletter", args=[self.newsletter.pk])
        for method in ("delete", "put", "patch"):
            with self.subTest(method=method):
                self.assertEqual(getattr(self.client, method)(url).status_code, 405)
                self.assertTrue(
                    Newsletter.objects.filter(pk=self.newsletter.pk).exists()
                )
        self.assertEqual(self.client.head(url).status_code, 200)
        self.assertTrue(Newsletter.objects.filter(pk=self.newsletter.pk).exists())

    def test_missing_newsletter_returns_404_without_other_deletions(self):
        """Unknown IDs cannot delete an unrelated newsletter."""
        self.client.force_login(self.author)
        url = reverse("delete_newsletter", args=[self.other_newsletter.pk + 10000])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.assertEqual(Newsletter.objects.count(), 2)
        self.assertEqual(Article.objects.count(), 1)
