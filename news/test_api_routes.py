"""Regression tests for the required article API URLs and legacy write aliases."""

from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Article, CustomUser, Newsletter


class ArticleAPIRouteTests(TestCase):
    """Check canonical URLs without weakening existing access and approval rules."""

    @classmethod
    def setUpTestData(cls):
        cls.author = CustomUser.objects.create_user(
            username="route_journalist", password="Test-api-pass-42!",
            role="journalist",
        )
        cls.other_author = CustomUser.objects.create_user(
            username="route_other_journalist", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="route_editor", role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="route_reader", role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="route_admin", password="Test-admin-pass-42!"
        )
        cls.approved = Article.objects.create(
            title="Approved route target", content="Original published body.",
            author=cls.author, approved=True,
        )
        cls.pending = Article.objects.create(
            title="Pending route target", content="Original pending body.",
            author=cls.author,
        )
        cls.other_approved = Article.objects.create(
            title="Another author's route target", content="Other published body.",
            author=cls.other_author, approved=True,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Retained API route newsletter", description="Test.",
            author=cls.other_author,
        )
        cls.newsletter.articles.add(cls.other_approved)
        cls.payload = {
            "title": "API route submission", "content": "Submitted article content.",
            "author": cls.other_author.pk, "approved": True,
            "editor_feedback": "Forged editorial notes.",
        }

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.author)

    def test_collection_lists_approved_articles_and_accepts_journalist_post(self):
        """GET and POST share /api/articles/ with their own role restrictions."""
        url = reverse("api_articles")
        self.assertEqual(url, "/api/articles/")
        response = self.api.post(url, self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        article = Article.objects.get(pk=response.data["id"])
        self.assertEqual(article.author, self.author)
        self.assertFalse(article.approved)
        self.assertEqual(article.editor_feedback, "")
        self.api.force_authenticate(user=self.reader)
        response = self.api.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertSetEqual(
            {article["id"] for article in response.data},
            {self.approved.pk, self.other_approved.pk},
        )

    def test_only_journalists_can_post_to_collection(self):
        """Readers, editors, and unauthenticated callers cannot create articles."""
        for user in (None, self.reader, self.editor, self.admin):
            with self.subTest(user=user):
                self.api.force_authenticate(user=user)
                response = self.api.post(
                    reverse("api_articles"), self.payload, format="json"
                )
                self.assertEqual(response.status_code, 401 if user is None else 403)
        self.assertEqual(Article.objects.count(), 3)

    def test_detail_reads_and_heads_only_expose_approved_content(self):
        """Adding write methods must not make drafts publicly readable."""
        users = (
            self.author, self.other_author, self.reader, self.editor, self.admin,
        )
        for user in users:
            self.api.force_authenticate(user=user)
            for method in ("get", "head"):
                for article, expected in ((self.approved, 200), (self.pending, 404)):
                    with self.subTest(user=user, method=method, article=article.pk):
                        url = reverse("api_article_detail", args=[article.pk])
                        self.assertEqual(
                            getattr(self.api, method)(url).status_code, expected
                        )
        self.api.force_authenticate(user=None)
        self.assertEqual(self.api.get(
            reverse("api_article_detail", args=[self.approved.pk])
        ).status_code, 401)

    def test_journalist_put_and_patch_use_ownership_and_reapproval_rules(self):
        """The required detail URL shares the existing editorial write policy."""
        for method in ("put", "patch"):
            with self.subTest(method=method):
                article = Article.objects.create(
                    title="Canonical published edit", content="Original body.",
                    author=self.author, approved=True,
                )
                url = reverse("api_article_detail", args=[article.pk])
                self.assertEqual(url, f"/api/articles/{article.pk}/")
                response = self.api.patch(url, {}, format="json")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    self.api.patch(url, {"title": ""}, format="json").status_code, 400
                )
                article.refresh_from_db()
                self.assertTrue(article.approved)
                response = getattr(self.api, method)(url, self.payload, format="json")
                self.assertEqual(response.status_code, 200)
                article.refresh_from_db()
                self.assertEqual(article.title, self.payload["title"])
                self.assertEqual(article.author, self.author)
                self.assertFalse(article.approved)
                self.assertEqual(article.editor_feedback, "")
                self.assertEqual(self.api.get(url).status_code, 404)
                self.assertEqual(self.api.get(
                    reverse("api_article_manage", args=[article.pk])
                ).status_code, 200)

    def test_editor_and_admin_updates_preserve_author_and_approval(self):
        """Editorial users can update another author's pending or approved article."""
        for user in (self.editor, self.admin):
            self.api.force_authenticate(user=user)
            for approved in (False, True):
                with self.subTest(user=user, approved=approved):
                    article = Article.objects.create(
                        title="Canonical editorial edit", content="Original.",
                        author=self.other_author, approved=approved,
                    )
                    response = self.api.patch(
                        reverse("api_article_detail", args=[article.pk]),
                        dict(
                            self.payload, author=self.author.pk, approved=not approved
                        ),
                        format="json",
                    )
                    self.assertEqual(response.status_code, 200)
                    article.refresh_from_db()
                    self.assertEqual(article.author, self.other_author)
                    self.assertEqual(article.approved, approved)
                    self.assertEqual(article.editor_feedback, "")

    def test_detail_writes_reject_guests_readers_and_other_authors(self):
        """PUT, PATCH, and DELETE cannot bypass ownership at the new entry point."""
        for user in (None, self.reader, self.other_author):
            self.api.force_authenticate(user=user)
            for article in (self.pending, self.approved):
                url = reverse("api_article_detail", args=[article.pk])
                for method in ("put", "patch", "delete"):
                    with self.subTest(user=user, article=article.pk, method=method):
                        response = getattr(self.api, method)(
                            url, self.payload, format="json"
                        )
                        self.assertEqual(
                            response.status_code, 401 if user is None else 403
                        )
        self.pending.refresh_from_db()
        self.approved.refresh_from_db()
        self.assertEqual(self.pending.title, "Pending route target")
        self.assertTrue(self.approved.approved)

    def test_canonical_deletion_preserves_newsletters_and_unrelated_articles(self):
        """Owning and editorial users can delete at every approval stage."""
        for user in (self.author, self.editor, self.admin):
            self.api.force_authenticate(user=user)
            for approved in (False, True):
                article = Article.objects.create(
                    title="Canonical deletion target", content="Test.",
                    author=self.author, approved=approved,
                )
                self.newsletter.articles.add(article)
                response = self.api.delete(
                    reverse("api_article_detail", args=[article.pk])
                )
                self.assertEqual(response.status_code, 204)
                self.assertFalse(Article.objects.filter(pk=article.pk).exists())
                self.assertTrue(
                    Newsletter.objects.filter(pk=self.newsletter.pk).exists()
                )
                self.assertEqual(
                    list(self.newsletter.articles.all()), [self.other_approved]
                )

    def test_missing_detail_targets_return_404_without_creating_content(self):
        """Unknown write URLs must not create or delete unrelated articles."""
        url = reverse("api_article_detail", args=[self.other_approved.pk + 10000])
        for method in ("get", "put", "patch", "delete"):
            self.assertEqual(getattr(self.api, method)(
                url, self.payload, format="json"
            ).status_code, 404)
        self.assertEqual(Article.objects.count(), 3)

    def test_legacy_create_and_management_aliases_still_work(self):
        """Existing API clients retain access to the original write URLs."""
        response = self.api.post(
            reverse("api_article_create"), self.payload, format="json"
        )
        self.assertEqual(response.status_code, 201)
        article = Article.objects.get(pk=response.data["id"])
        self.assertEqual(article.author, self.author)
        self.assertFalse(article.approved)
        legacy = reverse("api_article_manage", args=[article.pk])
        self.assertEqual(self.api.get(legacy).status_code, 200)
        self.assertEqual(self.api.patch(
            legacy, {"content": "Updated through legacy URL."}, format="json"
        ).status_code, 200)
        self.assertEqual(self.api.delete(legacy).status_code, 204)
        self.assertFalse(Article.objects.filter(pk=article.pk).exists())

    def test_real_token_authentication_supports_canonical_crud(self):
        """Obtain a token and exercise the required URLs without force_authenticate."""
        client = APIClient()
        token_response = client.post(reverse("api_token"), {
            "username": self.author.username, "password": "Test-api-pass-42!",
        }, format="json")
        self.assertEqual(token_response.status_code, 200)
        client.credentials(
            HTTP_AUTHORIZATION="Token " + token_response.data["token"]
        )
        self.assertEqual(client.get(reverse("api_articles")).status_code, 200)
        response = client.post(reverse("api_articles"), self.payload, format="json")
        self.assertEqual(response.status_code, 201)
        url = reverse("api_article_detail", args=[response.data["id"]])
        self.assertEqual(client.put(
            url, {"title": "Token edit", "content": "Token-authenticated update."},
            format="json",
        ).status_code, 200)
        self.assertEqual(client.delete(url).status_code, 204)
        client.credentials(HTTP_AUTHORIZATION="Token invalid-token")
        self.assertEqual(client.get(reverse("api_articles")).status_code, 401)
