"""Regression tests for direct article editing on the website and API."""

from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Article, CustomUser, Newsletter


class ArticleEditingTests(TestCase):
    """Protect article ownership and editorial approval across both interfaces."""

    @classmethod
    def setUpTestData(cls):
        cls.author = CustomUser.objects.create_user(
            username="article_edit_author", role="journalist"
        )
        cls.other_author = CustomUser.objects.create_user(
            username="article_edit_other", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="article_edit_editor", role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="article_edit_reader", role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="article_edit_admin", password="Test-admin-pass-42!"
        )
        cls.pending = Article.objects.create(
            title="Pending target", content="Original pending content.",
            author=cls.author,
        )
        cls.revision = Article.objects.create(
            title="Revision target", content="Original revision content.",
            author=cls.author, editor_feedback="Clarify the source.",
        )
        cls.published = Article.objects.create(
            title="Published target", content="Original published content.",
            author=cls.author, approved=True,
        )
        cls.other_article = Article.objects.create(
            title="Other published target", content="Other original content.",
            author=cls.other_author, approved=True,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Edited article newsletter", description="Test.", author=cls.author
        )
        cls.newsletter.articles.add(cls.published)
        cls.edit_data = {
            "title": "Updated article",
            "content": "Updated article content.",
            "author": cls.other_author.pk,
            "approved": True,
            "editor_feedback": "Forged notes.",
        }

    def setUp(self):
        self.api = APIClient()

    def test_author_can_edit_articles_at_every_stage(self):
        """Editing does not require a revision request or pending approval."""
        self.client.force_login(self.author)
        for article in (self.pending, self.revision, self.published):
            with self.subTest(article=article.pk):
                feedback = article.editor_feedback
                url = reverse("update_article", args=[article.pk])
                page = self.client.get(url)
                self.assertTemplateUsed(page, "news/update_article.html")
                self.assertEqual(page.context["form"].initial["title"], article.title)
                response = self.client.post(url, self.edit_data)
                self.assertRedirects(
                    response, reverse("my_articles"), fetch_redirect_response=False
                )
                article.refresh_from_db()
                self.assertEqual(article.title, "Updated article")
                self.assertEqual(article.content, "Updated article content.")
                self.assertEqual(article.author, self.author)
                self.assertFalse(article.approved)
                self.assertEqual(article.editor_feedback, feedback)

    def test_changed_published_article_is_hidden_until_reapproved(self):
        """Edited published content disappears from public articles and newsletters."""
        self.client.force_login(self.author)
        url = reverse("update_article", args=[self.published.pk])
        self.assertContains(
            self.client.get(url),
            "Changes to this published article will be sent for editorial approval.",
        )
        response = self.client.post(url, self.edit_data, follow=True)
        self.assertContains(response, "returned for editorial approval")
        self.client.logout()
        self.assertEqual(
            self.client.get(
                reverse("article_detail", args=[self.published.pk])
            ).status_code,
            404,
        )
        self.assertNotContains(
            self.client.get(reverse("articles")), "Updated article"
        )
        self.assertNotContains(
            self.client.get(reverse("newsletter_detail", args=[self.newsletter.pk])),
            "Updated article",
        )
        self.api.force_authenticate(user=self.reader)
        ids = [row["id"] for row in self.api.get(reverse("api_articles")).data]
        self.assertNotIn(self.published.pk, ids)

        self.api.force_authenticate(user=self.editor)
        with patch("news.approval.post_approval_log"):
            response = self.api.post(
                reverse("api_article_approve", args=[self.published.pk])
            )
        self.assertEqual(response.status_code, 200)
        self.assertContains(
            self.client.get(reverse("article_detail", args=[self.published.pk])),
            "Updated article content.",
        )
        self.assertContains(
            self.client.get(reverse("newsletter_detail", args=[self.newsletter.pk])),
            "Updated article",
        )

    def test_editor_and_admin_preserve_authorship_and_approval(self):
        """Editorial users can edit all stages without changing publication status."""
        for user in (self.editor, self.admin):
            self.client.force_login(user)
            for article in (self.pending, self.revision, self.published):
                with self.subTest(user=user.username, article=article.pk):
                    approved = article.approved
                    feedback = article.editor_feedback
                    response = self.client.post(
                        reverse("update_article", args=[article.pk]), self.edit_data
                    )
                    expected = (
                        reverse("article_detail", args=[article.pk])
                        if approved else reverse("review_articles")
                    )
                    self.assertRedirects(
                        response, expected, fetch_redirect_response=False
                    )
                    article.refresh_from_db()
                    self.assertEqual(article.author, self.author)
                    self.assertEqual(article.approved, approved)
                    self.assertEqual(article.editor_feedback, feedback)

    def test_website_rejects_guests_readers_and_other_authors(self):
        """Changing the URL must not bypass role or ownership checks."""
        url = reverse("update_article", args=[self.published.pk])
        for user in (None, self.reader, self.other_author):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for method in ("get", "post"):
                with self.subTest(user=user, method=method):
                    response = (
                        self.client.get(url) if method == "get"
                        else self.client.post(url, self.edit_data)
                    )
                    if user is None:
                        self.assertRedirects(
                            response, f'{reverse("login")}?next={url}',
                            fetch_redirect_response=False,
                        )
                    else:
                        self.assertEqual(response.status_code, 403)
        self.published.refresh_from_db()
        self.assertEqual(self.published.title, "Published target")
        self.assertTrue(self.published.approved)

    def test_noop_and_invalid_website_saves_preserve_publication(self):
        """Unchanged or invalid form data must not withdraw published content."""
        self.client.force_login(self.author)
        url = reverse("update_article", args=[self.published.pk])
        self.client.post(url, {
            "title": self.published.title, "content": self.published.content,
        })
        self.published.refresh_from_db()
        self.assertTrue(self.published.approved)
        response = self.client.post(url, dict(self.edit_data, title=""))
        self.assertEqual(response.status_code, 200)
        self.assertIn("title", response.context["form"].errors)
        self.published.refresh_from_db()
        self.assertTrue(self.published.approved)
        self.assertEqual(self.published.content, "Original published content.")

    def test_revision_notes_remain_until_explicit_resubmission(self):
        """Both interfaces preserve the existing feedback and resubmit flow."""
        self.client.force_login(self.author)
        self.client.post(
            reverse("update_article", args=[self.revision.pk]), self.edit_data
        )
        self.api.force_authenticate(user=self.author)
        self.api.patch(
            reverse("api_article_manage", args=[self.revision.pk]),
            dict(self.edit_data, content="Further revision."), format="json",
        )
        self.revision.refresh_from_db()
        self.assertEqual(self.revision.editor_feedback, "Clarify the source.")
        self.client.post(reverse("resubmit_article", args=[self.revision.pk]))
        self.revision.refresh_from_db()
        self.assertEqual(self.revision.editor_feedback, "")
        self.assertFalse(self.revision.approved)

    def test_edit_links_match_ownership_and_dashboard_access(self):
        """Published pages and dashboards expose only authorised editing links."""
        cases = (
            (None, ()), (self.reader, ()),
            (self.author, (self.published.pk,)),
            (self.other_author, (self.other_article.pk,)),
            (self.editor, (self.published.pk, self.other_article.pk)),
            (self.admin, (self.published.pk, self.other_article.pk)),
        )
        for user, editable in cases:
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            listing = self.client.get(reverse("articles"))
            for article in (self.published, self.other_article):
                detail = self.client.get(reverse("article_detail", args=[article.pk]))
                link = f'href="{reverse("update_article", args=[article.pk])}"'
                for page in (listing, detail):
                    if article.pk in editable:
                        self.assertContains(page, link, count=1)
                    else:
                        self.assertNotContains(page, link)
        self.client.force_login(self.author)
        dashboard = self.client.get(reverse("my_articles"))
        for article in (self.pending, self.revision, self.published):
            self.assertContains(
                dashboard, f'href="{reverse("update_article", args=[article.pk])}"'
            )
        self.assertContains(
            dashboard,
            f'action="{reverse("resubmit_article", args=[self.revision.pk])}"',
        )
        self.client.force_login(self.editor)
        review = self.client.get(reverse("review_articles"))
        for article in (self.pending, self.revision):
            self.assertContains(
                review, f'href="{reverse("update_article", args=[article.pk])}"'
            )

    def test_web_saves_require_csrf_and_unknown_ids_return_404(self):
        """Protect saves and return a normal error for a missing article."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        url = reverse("update_article", args=[self.pending.pk])
        self.assertEqual(client.post(url, self.edit_data).status_code, 403)
        page = client.get(url)
        self.assertEqual(client.post(
            url, self.edit_data,
            HTTP_X_CSRFTOKEN=page.cookies["csrftoken"].value,
        ).status_code, 302)
        self.client.force_login(self.author)
        response = self.client.get(
            reverse("update_article", args=[self.other_article.pk + 10000])
        )
        self.assertEqual(response.status_code, 404)

    def test_api_enforces_ownership_for_all_management_methods(self):
        """API access cannot disclose or modify another journalist's draft."""
        url = reverse("api_article_manage", args=[self.pending.pk])
        for user in (None, self.reader, self.other_author):
            self.api.force_authenticate(user=user)
            for method in ("get", "put", "patch", "delete"):
                response = getattr(self.api, method)(
                    url, self.edit_data, format="json"
                )
                self.assertEqual(response.status_code, 401 if user is None else 403)
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.title, "Pending target")

    def test_api_journalist_put_and_patch_return_changes_for_review(self):
        """Author, approval and feedback cannot be spoofed through update data."""
        self.api.force_authenticate(user=self.author)
        for method in ("put", "patch"):
            article = Article.objects.create(
                title="API published target", content="Original.",
                author=self.author, approved=True,
            )
            response = getattr(self.api, method)(
                reverse("api_article_manage", args=[article.pk]),
                self.edit_data, format="json",
            )
            self.assertEqual(response.status_code, 200)
            article.refresh_from_db()
            self.assertEqual(article.title, "Updated article")
            self.assertEqual(article.author, self.author)
            self.assertFalse(article.approved)
            self.assertEqual(article.editor_feedback, "")

    def test_api_editor_and_admin_keep_status_and_original_author(self):
        """Editorial API changes retain publication status and editorial notes."""
        for user in (self.editor, self.admin):
            self.api.force_authenticate(user=user)
            for approved in (False, True):
                article = Article.objects.create(
                    title="API editorial target", content="Original.",
                    author=self.author, approved=approved,
                    editor_feedback="Preserve editorial notes.",
                )
                response = self.api.patch(
                    reverse("api_article_manage", args=[article.pk]),
                    dict(self.edit_data, approved=not approved), format="json",
                )
                self.assertEqual(response.status_code, 200)
                article.refresh_from_db()
                self.assertEqual(article.author, self.author)
                self.assertEqual(article.approved, approved)
                self.assertEqual(
                    article.editor_feedback, "Preserve editorial notes."
                )

    def test_api_noop_invalid_updates_and_creation_cannot_bypass_approval(self):
        """Approval fields are controlled by the dedicated editorial workflow."""
        self.api.force_authenticate(user=self.author)
        url = reverse("api_article_manage", args=[self.published.pk])
        for data in ({}, {"title": self.published.title}, {"approved": False}):
            self.assertEqual(self.api.patch(url, data, format="json").status_code, 200)
            self.published.refresh_from_db()
            self.assertTrue(self.published.approved)
        self.assertEqual(
            self.api.patch(url, {"title": ""}, format="json").status_code, 400
        )
        self.published.refresh_from_db()
        self.assertTrue(self.published.approved)
        response = self.api.post(
            reverse("api_article_create"), self.edit_data, format="json"
        )
        self.assertEqual(response.status_code, 201)
        article = Article.objects.get(pk=response.data["id"])
        self.assertFalse(article.approved)
        self.assertEqual(article.editor_feedback, "")
        self.assertEqual(article.author, self.author)

    def test_api_deletion_matches_article_ownership_rules(self):
        """The API permits approved deletion only for owning or editorial users."""
        self.api.force_authenticate(user=self.other_author)
        response = self.api.delete(
            reverse("api_article_manage", args=[self.published.pk])
        )
        self.assertEqual(response.status_code, 403)
        for user in (self.author, self.editor, self.admin):
            article = Article.objects.create(
                title="Approved deletion target", content="Test.",
                author=self.author, approved=True,
            )
            self.api.force_authenticate(user=user)
            response = self.api.delete(
                reverse("api_article_manage", args=[article.pk])
            )
            self.assertEqual(response.status_code, 204)
            self.assertFalse(Article.objects.filter(pk=article.pk).exists())
        self.api.force_authenticate(user=self.author)
        self.assertEqual(self.api.delete(
            reverse("api_article_manage", args=[self.pending.pk])
        ).status_code, 204)
        self.assertFalse(Article.objects.filter(pk=self.pending.pk).exists())
