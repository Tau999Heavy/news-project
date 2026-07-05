"""Automated tests for the News Project REST API."""

from unittest.mock import patch
from rest_framework import status
from rest_framework.test import APITestCase

from .models import (
    Article,
    CustomUser,
    Newsletter,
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

    @patch("news.api_views.requests.post")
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
