"""Regression tests for article deletion and preservation of newsletters."""

from django.test import Client, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .models import Article, CustomUser, Newsletter


class ArticleDeletionTests(TestCase):
    """Enforce ownership at every approval stage in the website and API."""

    @classmethod
    def setUpTestData(cls):
        cls.author = CustomUser.objects.create_user(
            username="article_delete_author", role="journalist"
        )
        cls.other_author = CustomUser.objects.create_user(
            username="article_delete_other", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="article_delete_editor", role="editor"
        )
        cls.reader = CustomUser.objects.create_user(
            username="article_delete_reader", role="reader"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="article_delete_admin", password="Test-admin-pass-42!"
        )
        cls.published = Article.objects.create(
            title="Published deletion target", content="Owned article.",
            author=cls.author, approved=True,
        )
        cls.pending = Article.objects.create(
            title="Pending deletion target", content="Pending owned article.",
            author=cls.author,
        )
        cls.other_article = Article.objects.create(
            title="Other author's published article", content="Keep this article.",
            author=cls.other_author, approved=True,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Retained newsletter", description="Shared article collection.",
            author=cls.other_author,
        )
        cls.newsletter.articles.add(cls.published, cls.other_article)

    def test_author_can_confirm_and_delete_own_articles_at_all_stages(self):
        """GET and Cancel are non-destructive; POST removes only the chosen article."""
        self.client.force_login(self.author)
        stages = ((False, ""), (False, "Clarify the source."), (True, ""))
        for approved, feedback in stages:
            with self.subTest(approved=approved, feedback=feedback):
                article = Article.objects.create(
                    title="Confirm own article deletion", content="Test.",
                    author=self.author, approved=approved, editor_feedback=feedback,
                )
                self.newsletter.articles.add(article)
                url = reverse("delete_article", args=[article.pk])
                page = self.client.get(url)
                self.assertTemplateUsed(page, "news/delete_article.html")
                self.assertContains(page, article.title)
                self.assertContains(page, 'method="post"')
                self.assertContains(page, 'name="csrfmiddlewaretoken"')
                cancel = (
                    reverse("article_detail", args=[article.pk])
                    if approved else reverse("my_articles")
                )
                self.assertContains(page, f'href="{cancel}"')
                self.assertTrue(Article.objects.filter(pk=article.pk).exists())
                self.assertEqual(self.client.get(cancel).status_code, 200)

                response = self.client.post(url, follow=True)
                self.assertRedirects(response, reverse("my_articles"))
                self.assertContains(response, "Article deleted successfully.")
                self.assertFalse(Article.objects.filter(pk=article.pk).exists())
                self.assertTrue(
                    Newsletter.objects.filter(pk=self.newsletter.pk).exists()
                )
                self.assertEqual(self.newsletter.articles.count(), 2)
                self.assertTrue(
                    self.newsletter.articles.filter(pk=self.other_article.pk).exists()
                )

    def test_editor_and_admin_can_delete_any_article_at_all_stages(self):
        """Editorial accounts can delete pending and published articles by others."""
        for user in (self.editor, self.admin):
            self.client.force_login(user)
            for approved in (False, True):
                with self.subTest(user=user.username, approved=approved):
                    article = Article.objects.create(
                        title="Editorial deletion target", content="Test.",
                        author=self.other_author, approved=approved,
                    )
                    url = reverse("delete_article", args=[article.pk])
                    self.assertEqual(self.client.get(url).status_code, 200)
                    response = self.client.post(url)
                    expected = reverse(
                        "articles" if approved else "review_articles"
                    )
                    self.assertRedirects(
                        response, expected, fetch_redirect_response=False
                    )
                    self.assertFalse(Article.objects.filter(pk=article.pk).exists())
                    self.assertTrue(
                        Article.objects.filter(pk=self.other_article.pk).exists()
                    )

    def test_guests_readers_and_other_authors_cannot_delete(self):
        """Both the confirmation and POST URL enforce authentication and ownership."""
        for user in (None, self.reader, self.other_author):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            for article in (self.pending, self.published):
                url = reverse("delete_article", args=[article.pk])
                for method in ("get", "post"):
                    with self.subTest(user=user, article=article.pk, method=method):
                        response = getattr(self.client, method)(url)
                        if user is None:
                            self.assertRedirects(
                                response, f'{reverse("login")}?next={url}',
                                fetch_redirect_response=False,
                            )
                        else:
                            self.assertEqual(response.status_code, 403)
        self.assertTrue(Article.objects.filter(pk=self.published.pk).exists())
        self.assertTrue(Article.objects.filter(pk=self.pending.pk).exists())
        self.assertEqual(self.newsletter.articles.count(), 2)

    def test_delete_links_follow_ownership_on_public_and_dashboard_pages(self):
        """Show deletion controls for approved as well as pending owned articles."""
        cases = (
            (None, ()), (self.reader, ()),
            (self.author, (self.published.pk,)),
            (self.other_author, (self.other_article.pk,)),
            (self.editor, (self.published.pk, self.other_article.pk)),
            (self.admin, (self.published.pk, self.other_article.pk)),
        )
        for user, deletable in cases:
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            listing = self.client.get(reverse("articles"))
            for article in (self.published, self.other_article):
                detail = self.client.get(reverse("article_detail", args=[article.pk]))
                link = f'href="{reverse("delete_article", args=[article.pk])}"'
                for page in (listing, detail):
                    if article.pk in deletable:
                        self.assertContains(page, link, count=1)
                    else:
                        self.assertNotContains(page, link)
        self.client.force_login(self.author)
        dashboard = self.client.get(reverse("my_articles"))
        for article in (self.pending, self.published):
            self.assertContains(
                dashboard, f'href="{reverse("delete_article", args=[article.pk])}"'
            )
        self.client.force_login(self.editor)
        self.assertContains(
            self.client.get(reverse("review_articles")),
            f'href="{reverse("delete_article", args=[self.pending.pk])}"',
        )

    def test_deletion_requires_csrf_post_and_existing_article(self):
        """Unsupported methods and missing tokens cannot delete an article."""
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.author)
        url = reverse("delete_article", args=[self.published.pk])
        self.assertEqual(client.post(url).status_code, 403)
        self.client.force_login(self.author)
        for method in ("delete", "put", "patch"):
            self.assertEqual(getattr(self.client, method)(url).status_code, 405)
        self.assertEqual(self.client.head(url).status_code, 200)
        self.assertTrue(Article.objects.filter(pk=self.published.pk).exists())
        missing = reverse("delete_article", args=[self.other_article.pk + 10000])
        self.assertEqual(self.client.get(missing).status_code, 404)
        self.assertEqual(self.client.post(missing).status_code, 404)
        page = client.get(url)
        response = client.post(
            url, HTTP_X_CSRFTOKEN=page.cookies["csrftoken"].value
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Article.objects.filter(pk=self.published.pk).exists())
        self.assertTrue(Newsletter.objects.filter(pk=self.newsletter.pk).exists())
        self.assertEqual(list(self.newsletter.articles.all()), [self.other_article])

    def test_api_deletion_uses_same_roles_and_preserves_newsletters(self):
        """API deletion enforces ownership and preserves newsletters."""
        api = APIClient()
        for user in (None, self.reader, self.other_author):
            api.force_authenticate(user=user)
            for article in (self.pending, self.published):
                response = api.delete(
                    reverse("api_article_manage", args=[article.pk])
                )
                self.assertEqual(response.status_code, 401 if user is None else 403)
        for user in (self.author, self.editor, self.admin):
            api.force_authenticate(user=user)
            for approved in (False, True):
                article = Article.objects.create(
                    title="API deletion target", content="Test.",
                    author=self.author, approved=approved,
                )
                self.newsletter.articles.add(article)
                response = api.delete(
                    reverse("api_article_manage", args=[article.pk])
                )
                self.assertEqual(response.status_code, 204)
                self.assertFalse(Article.objects.filter(pk=article.pk).exists())
                self.assertTrue(
                    Newsletter.objects.filter(pk=self.newsletter.pk).exists()
                )
                self.assertEqual(self.newsletter.articles.count(), 2)
