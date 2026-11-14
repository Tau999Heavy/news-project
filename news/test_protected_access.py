"""Regression tests for login redirects and protected page role restrictions."""

from django.test import TestCase
from django.urls import reverse

from .models import Article, CustomUser, Publisher


class ProtectedPageAccessTests(TestCase):
    """Guests must reach Login before views inspect role-specific user fields."""

    @classmethod
    def setUpTestData(cls):
        cls.author = CustomUser.objects.create_user(
            username="protected_journalist", password="Test-account-pass-42!",
            role="journalist",
        )
        cls.editor = CustomUser.objects.create_user(
            username="protected_editor", password="Test-account-pass-42!",
            role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="protected_reader", password="Test-account-pass-42!",
            role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="protected_admin", password="Test-admin-pass-42!"
        )
        cls.article = Article.objects.create(
            title="Protected revision target", content="Original content.",
            author=cls.author,
        )

    def protected_urls(self):
        return (
            reverse("create_article"), reverse("create_publisher"),
            reverse("request_revision", args=[self.article.pk]),
        )

    def test_guests_get_login_redirect_for_get_and_post_without_changes(self):
        """Valid-looking POST data must not create content before authentication."""
        data = {
            "title": "Unwanted article", "content": "Do not save.",
            "name": "Unwanted publisher", "description": "Do not save.",
            "editor_feedback": "Do not save feedback.",
        }
        for url in self.protected_urls():
            for method in ("get", "post"):
                with self.subTest(url=url, method=method):
                    response = (
                        self.client.get(url) if method == "get"
                        else self.client.post(url, data)
                    )
                    self.assertRedirects(
                        response, f'{reverse("login")}?next={url}',
                        fetch_redirect_response=False,
                    )
        self.assertEqual(Article.objects.count(), 1)
        self.assertFalse(Publisher.objects.exists())
        self.article.refresh_from_db()
        self.assertEqual(self.article.editor_feedback, "")
        self.assertFalse(self.article.approved)

    def test_disallowed_authenticated_roles_still_get_403(self):
        """Fixing guest redirects must not weaken existing role restrictions."""
        create_article, create_publisher, revision = self.protected_urls()
        cases = (
            (self.reader, (create_article, create_publisher, revision)),
            (self.author, (create_publisher, revision)),
            (self.editor, (create_article,)),
        )
        for user, urls in cases:
            self.client.force_login(user)
            for url in urls:
                for method in ("get", "post"):
                    with self.subTest(user=user.username, url=url, method=method):
                        self.assertEqual(
                            getattr(self.client, method)(url).status_code, 403
                        )
        self.assertEqual(Article.objects.count(), 1)
        self.assertFalse(Publisher.objects.exists())

    def test_allowed_roles_and_admin_still_reach_forms(self):
        """Journalists and editorial users keep their intended access."""
        create_article, create_publisher, revision = self.protected_urls()
        cases = (
            (self.author, (create_article,)),
            (self.editor, (create_publisher, revision)),
            (self.admin, (create_article, create_publisher, revision)),
        )
        for user, urls in cases:
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)
        self.client.force_login(self.editor)
        response = self.client.post(revision, {"editor_feedback": "Clarify the date."})
        self.assertRedirects(
            response, reverse("review_articles"), fetch_redirect_response=False
        )
        self.article.refresh_from_db()
        self.assertEqual(self.article.editor_feedback, "Clarify the date.")

    def test_login_opens_home_before_journalist_navigates_to_create(self):
        """Login opens Home and the allowed form can then be used normally."""
        destination = reverse("create_article")
        response = self.client.get(destination)
        response = self.client.post(response.url, {
            "username": self.author.username, "password": "Test-account-pass-42!",
        })
        self.assertRedirects(response, reverse("home"))
        response = self.client.post(destination, {
            "title": "Created after login", "content": "Authenticated content.",
            "publisher": "",
        })
        self.assertRedirects(
            response, reverse("articles"), fetch_redirect_response=False
        )
        created = Article.objects.get(title="Created after login")
        self.assertEqual(created.author, self.author)
        self.assertFalse(created.approved)

    def test_all_roles_open_home_regardless_of_next_parameters(self):
        """Neither query strings nor submitted fields control the destination."""
        cases = (
            (self.reader, "Test-account-pass-42!"),
            (self.author, "Test-account-pass-42!"),
            (self.editor, "Test-account-pass-42!"),
            (self.admin, "Test-admin-pass-42!"),
        )
        destinations = (
            ("", {}),
            ("?next=/articles/review/", {}),
            ("", {"next": "/articles/review/"}),
            ("?next=/articles/review/", {"next": "/subscriptions/"}),
            ("?next=https://example.com/", {"next": "https://example.com/"}),
        )
        for user, password in cases:
            for query, extra in destinations:
                with self.subTest(user=user.username, query=query, extra=extra):
                    self.client.logout()
                    response = self.client.post(reverse("login") + query, {
                        "username": user.username, "password": password, **extra,
                    })
                    self.assertRedirects(response, reverse("home"))
                    self.assertEqual(
                        self.client.session["_auth_user_id"], str(user.pk)
                    )

    def test_reader_login_from_revision_page_opens_home_then_blocks_direct_visit(self):
        """Logging in succeeds even when the original destination is forbidden."""
        revision = reverse("request_revision", args=[self.article.pk])
        login_url = self.client.get(revision).url
        response = self.client.post(login_url, {
            "username": self.reader.username, "password": "Test-account-pass-42!",
        })
        self.assertRedirects(response, reverse("home"))
        for method in ("get", "post"):
            self.assertEqual(
                getattr(self.client, method)(revision).status_code, 403
            )
        self.article.refresh_from_db()
        self.assertEqual(self.article.editor_feedback, "")

    def test_failed_login_stays_on_login_with_warning(self):
        """Invalid credentials still show the existing warning banner."""
        response = self.client.post(reverse("login") + "?next=/articles/review/", {
            "username": self.reader.username, "password": "Wrong-password!",
        })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="message-warning" id="login-errors"')
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_default_dashboard_and_resubmit_login_redirects_use_real_login_page(self):
        """Other default login mixins must not point to a missing /accounts/login/."""
        url = reverse("my_articles")
        self.assertRedirects(
            self.client.get(url), f'{reverse("login")}?next={url}',
            fetch_redirect_response=False,
        )
        url = reverse("resubmit_article", args=[self.article.pk])
        self.assertRedirects(
            self.client.post(url), f'{reverse("login")}?next={url}',
            fetch_redirect_response=False,
        )
