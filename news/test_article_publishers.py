"""API publisher membership tests for article creation and updates."""

from uuid import uuid4

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from .forms import ArticleForm
from .models import Article, CustomUser, Publisher
from .serializers import ArticleSerializer


class ArticlePublisherAccessTests(TestCase):
    """Journalists may select their own publishers or submit independently."""

    @classmethod
    def setUpTestData(cls):
        cls.author = CustomUser.objects.create_user(
            username="publisher_author", role="journalist"
        )
        cls.other_author = CustomUser.objects.create_user(
            username="publisher_other_author", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="publisher_editor", role="editor"
        )
        cls.administrator = CustomUser.objects.create_superuser(
            username="publisher_administrator"
        )
        cls.assigned = Publisher.objects.create(
            name="Assigned publisher", description="Test"
        )
        cls.second = Publisher.objects.create(
            name="Second publisher", description="Test"
        )
        cls.unassigned = Publisher.objects.create(
            name="Other publisher", description="Test"
        )
        cls.assigned.journalists.add(cls.author)
        cls.second.journalists.add(cls.author)
        cls.unassigned.journalists.add(cls.other_author)
        cls.payload = {
            "title": "Publisher API submission", "content": "Original content",
        }

    def setUp(self):
        self.api = APIClient()
        self.api.force_authenticate(user=self.author)

    def creation_urls(self):
        return (reverse("api_articles"), reverse("api_article_create"))

    def update_urls(self, article):
        return (
            reverse("api_article_detail", args=[article.pk]),
            reverse("api_article_manage", args=[article.pk]),
        )

    def article(self, publisher=None):
        return Article.objects.create(
            **self.payload, author=self.author, publisher=publisher,
            approved=True, editor_feedback="Preserve these notes on failed saves.",
            approval_event_id=uuid4(), approval_email_sent_at=timezone.now(),
        )

    def test_creation_accepts_each_assigned_publisher_on_both_urls(self):
        for url in self.creation_urls():
            for publisher in (self.assigned, self.second):
                with self.subTest(url=url, publisher=publisher.pk):
                    response = self.api.post(url, {
                        **self.payload, "publisher": publisher.pk,
                        "author": self.other_author.pk, "approved": True,
                    }, format="json")
                    self.assertEqual(response.status_code, 201, response.data)
                    article = Article.objects.get(pk=response.data["id"])
                    self.assertEqual(article.publisher, publisher)
                    self.assertEqual(article.author, self.author)
                    self.assertFalse(article.approved)

    def test_creation_accepts_omitted_or_null_publishers_for_independent_articles(self):
        for url in self.creation_urls():
            for extra in ({}, {"publisher": None}):
                with self.subTest(url=url, extra=extra):
                    response = self.api.post(
                        url, {**self.payload, **extra}, format="json"
                    )
                    self.assertEqual(response.status_code, 201, response.data)
                    article = Article.objects.get(pk=response.data["id"])
                    self.assertIsNone(article.publisher)
                    self.assertEqual(article.author, self.author)

    def test_creation_rejects_unassigned_or_unknown_publishers_without_saving(self):
        for url in self.creation_urls():
            for publisher_id in (self.unassigned.pk, self.unassigned.pk + 10000):
                with self.subTest(url=url, publisher=publisher_id):
                    response = self.api.post(url, {
                        **self.payload, "publisher": publisher_id,
                        "author": self.other_author.pk,
                    }, format="json")
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("publisher", response.data)
                    self.assertFalse(Article.objects.exists())

    def test_assigned_publisher_updates_return_changes_to_review(self):
        for route in ("api_article_detail", "api_article_manage"):
            for method in ("put", "patch"):
                with self.subTest(route=route, method=method):
                    article = self.article(self.assigned)
                    response = getattr(self.api, method)(
                        reverse(route, args=[article.pk]),
                        {**self.payload, "publisher": self.second.pk}, format="json",
                    )
                    self.assertEqual(response.status_code, 200, response.data)
                    article.refresh_from_db()
                    self.assertEqual(article.publisher, self.second)
                    self.assertEqual(article.author, self.author)
                    self.assertFalse(article.approved)
                    self.assertIsNone(article.approval_event_id)
                    self.assertIsNone(article.approval_email_sent_at)

    def test_rejected_publisher_updates_preserve_content_and_approval_tracking(self):
        article = self.article(self.assigned)
        before = Article.objects.filter(pk=article.pk).values().get()
        for url in self.update_urls(article):
            for method in ("put", "patch"):
                with self.subTest(url=url, method=method):
                    response = getattr(self.api, method)(url, {
                        "title": "Must not be saved",
                        "content": "Must not replace content",
                        "publisher": self.unassigned.pk, "author": self.other_author.pk,
                    }, format="json")
                    self.assertEqual(response.status_code, 400)
                    self.assertIn("publisher", response.data)
                    self.assertEqual(
                        Article.objects.filter(pk=article.pk).values().get(), before
                    )

    def test_put_and_patch_allow_switching_to_independent_publication(self):
        for route in ("api_article_detail", "api_article_manage"):
            for method in ("put", "patch"):
                article = self.article(self.assigned)
                response = getattr(self.api, method)(
                    reverse(route, args=[article.pk]),
                    {**self.payload, "publisher": None}, format="json",
                )
                self.assertEqual(response.status_code, 200, response.data)
                article.refresh_from_db()
                self.assertIsNone(article.publisher)
                self.assertFalse(article.approved)

    def test_editor_and_admin_can_reassign_publishers_without_changing_authorship(self):
        for user in (self.editor, self.administrator):
            self.api.force_authenticate(user=user)
            for route in ("api_article_detail", "api_article_manage"):
                for method in ("put", "patch"):
                    with self.subTest(user=user, route=route, method=method):
                        article = self.article(self.assigned)
                        response = getattr(self.api, method)(
                            reverse(route, args=[article.pk]),
                            {**self.payload, "publisher": self.unassigned.pk},
                            format="json",
                        )
                        self.assertEqual(response.status_code, 200, response.data)
                        article.refresh_from_db()
                        self.assertEqual(article.publisher, self.unassigned)
                        self.assertEqual(article.author, self.author)
                        self.assertTrue(article.approved)

    def test_removed_membership_blocks_selection_but_allows_content_edits(self):
        article = self.article(self.assigned)
        self.assigned.journalists.remove(self.author)
        for url in self.update_urls(article):
            with self.subTest(url=url):
                response = self.api.patch(
                    url, {"publisher": self.assigned.pk}, format="json"
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("publisher", response.data)
                response = self.api.patch(
                    url, {"title": "Content-only edit"}, format="json"
                )
                self.assertEqual(response.status_code, 200, response.data)
                article.refresh_from_db()
                self.assertEqual(article.publisher, self.assigned)
                self.assertEqual(article.title, "Content-only edit")

    def test_publisher_validation_requires_authenticated_serializer_context(self):
        serializer = ArticleSerializer(
            data={**self.payload, "publisher": self.assigned.pk}
        )
        self.assertFalse(serializer.is_valid())
        self.assertIn("publisher", serializer.errors)

    def test_website_creation_form_has_the_same_publisher_choices(self):
        form = ArticleForm(user=self.author)
        self.assertSetEqual(
            set(form.fields["publisher"].queryset), {self.assigned, self.second}
        )
        invalid = ArticleForm(
            data={**self.payload, "publisher": self.unassigned.pk}, user=self.author
        )
        self.assertFalse(invalid.is_valid())
        self.assertIn("publisher", invalid.errors)
        independent = ArticleForm(
            data={**self.payload, "publisher": ""}, user=self.author
        )
        self.assertTrue(independent.is_valid(), independent.errors)
