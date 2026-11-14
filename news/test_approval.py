"""Approval delivery tests, including a real HTTP callback and concurrent requests."""

from concurrent.futures import ThreadPoolExecutor
import json
from smtplib import SMTPException
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

import requests
from django.core import mail
from django.db import close_old_connections, connections
from django.test import LiveServerTestCase, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .approval import approve_article
from .models import Article, ApprovedArticleLog, CustomUser, Publisher


def local_logging_callback(url, **kwargs):
    """Exercise the real logging view while replacing only the HTTP transport."""
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=kwargs["headers"]["Authorization"])
    receipt = client.post(reverse("api_approved"), kwargs["json"], format="json")
    response = requests.Response()
    response.status_code = receipt.status_code
    response.url = url
    response.encoding = "utf-8"
    response._content = json.dumps(receipt.data).encode("utf-8")
    return response


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ApprovalWorkflowTests(TestCase):
    """Verify delivery, retries, authorization, privacy, and revision cycles."""

    @classmethod
    def setUpTestData(cls):
        cls.author = CustomUser.objects.create_user(
            username="approval_author", role="journalist"
        )
        cls.other_author = CustomUser.objects.create_user(
            username="approval_other", role="journalist", email="writer@example.com"
        )
        cls.editor = CustomUser.objects.create_user(
            username="approval_editor", role="editor"
        )
        cls.admin = CustomUser.objects.create_superuser(
            username="approval_admin", password="Test-admin-pass-42!"
        )
        cls.publisher = Publisher.objects.create(
            name="Approval Times", description="Approval testing."
        )
        cls.reader = CustomUser.objects.create_user(
            username="approval_reader", role="reader", email="journal@example.com"
        )
        publisher_reader = CustomUser.objects.create_user(
            username="approval_pub_reader", role="reader", email="publisher@example.com"
        )
        both_reader = CustomUser.objects.create_user(
            username="approval_both", role="reader", email="both@example.com"
        )
        inactive_reader = CustomUser.objects.create_user(
            username="approval_inactive", role="reader", email="inactive@example.com",
            is_active=False,
        )
        blank_reader = CustomUser.objects.create_user(
            username="approval_blank", role="reader", email=""
        )
        CustomUser.objects.create_user(
            username="approval_unrelated", role="reader", email="unrelated@example.com"
        )
        for reader in (
            cls.reader, both_reader, inactive_reader, blank_reader,
        ):
            reader.subscribed_journalists.add(cls.author)
        # Simulate legacy/imported invalid data to retain the email-recipient
        # safety check without using the now-protected related-manager add().
        CustomUser.subscribed_journalists.through.objects.create(
            from_customuser=cls.other_author, to_customuser=cls.author
        )
        publisher_reader.subscribed_publishers.add(cls.publisher)
        both_reader.subscribed_publishers.add(cls.publisher)
        cls.article = Article.objects.create(
            title="Article awaiting approval", content="Full approved article content.",
            author=cls.author, publisher=cls.publisher,
            editor_feedback="Check the source.",
        )

    def setUp(self):
        self.client.force_login(self.editor)
        self.api = APIClient()
        self.api.force_authenticate(user=self.editor)
        callback = patch(
            "news.approval.requests.post", side_effect=local_logging_callback
        )
        self.http = callback.start()
        self.addCleanup(callback.stop)

    def web_approve(self, follow=False):
        return self.client.post(
            reverse("approve_article", args=[self.article.pk]), follow=follow
        )

    def api_approve(self):
        return self.api.post(
            reverse("api_article_approve", args=[self.article.pk])
        )

    def test_website_approval_notifies_correct_readers_and_logs(self):
        response = self.web_approve(follow=True)
        self.assertRedirects(response, reverse("review_articles"))
        self.assertContains(response, "approved successfully")
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(self.article.editor_feedback, "")
        self.assertIsNotNone(self.article.approval_email_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [])
        self.assertEqual(len(message.bcc), 3)
        self.assertSetEqual(
            {email.casefold() for email in message.bcc},
            {"journal@example.com", "publisher@example.com", "both@example.com"},
        )
        self.assertIn(self.article.title, message.body)
        self.assertIn(self.article.content, message.body)
        log = ApprovedArticleLog.objects.get(article=self.article)
        self.assertEqual(log.approval_event_id, self.article.approval_event_id)
        self.http.assert_called_once()
        self.assertFalse(self.http.call_args.kwargs["allow_redirects"])
        self.assertEqual(self.http.call_args.kwargs["timeout"], 5)

    def test_api_and_administrator_approval_use_same_flow(self):
        response = self.api_approve()
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("approval_event_id", response.data)
        self.assertTrue(response.data["approved"])
        another = Article.objects.create(
            title="Administrator approval target", content="Test.",
            author=self.author, publisher=self.publisher,
        )
        self.api.force_authenticate(user=self.admin)
        response = self.api.post(reverse("api_article_approve", args=[another.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ApprovedArticleLog.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)

    def test_repeated_approval_across_interfaces_does_not_repeat_delivery(self):
        self.web_approve()
        self.article.refresh_from_db()
        event_id = self.article.approval_event_id
        self.assertEqual(self.api_approve().status_code, 200)
        response = self.web_approve(follow=True)
        self.assertContains(response, "is already approved")
        self.article.refresh_from_db()
        self.assertEqual(self.article.approval_event_id, event_id)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)
        self.http.assert_called_once()

    def test_independent_article_only_notifies_journalist_subscribers(self):
        self.article.publisher = None
        self.article.save(update_fields=["publisher"])
        self.assertEqual(self.api_approve().status_code, 200)
        self.assertSetEqual(
            {email.casefold() for email in mail.outbox[0].bcc},
            {"journal@example.com", "both@example.com"},
        )

    def test_no_subscribers_still_logs_without_sending_email(self):
        self.article.author = self.other_author
        self.article.publisher = None
        self.article.save(update_fields=["author", "publisher"])
        self.assertEqual(self.api_approve().status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_logging_failure_retries_without_resending_email(self):
        with patch(
            "news.approval.requests.post",
            side_effect=requests.ConnectionError("Temporary failure"),
        ), self.assertLogs("news.approval", level="WARNING"):
            response = self.web_approve(follow=True)
        self.assertContains(response, "Approval logging could not be completed")
        self.article.refresh_from_db()
        event_id = self.article.approval_event_id
        self.assertFalse(self.article.approved)
        self.assertEqual(self.article.editor_feedback, "Check the source.")
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)
        self.assertEqual(self.api_approve().status_code, 200)
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(self.article.approval_event_id, event_id)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_notification_failure_keeps_review_state_and_can_retry(self):
        with patch(
            "news.approval.EmailMessage.send", side_effect=SMTPException("Offline")
        ), self.assertLogs("news.approval", level="WARNING"):
            response = self.api_approve()
        self.assertEqual(response.status_code, 503)
        self.article.refresh_from_db()
        event_id = self.article.approval_event_id
        self.assertFalse(self.article.approved)
        self.assertIsNone(self.article.approval_email_sent_at)
        self.http.assert_not_called()
        self.assertEqual(self.api_approve().status_code, 200)
        self.article.refresh_from_db()
        self.assertEqual(self.article.approval_event_id, event_id)
        self.assertTrue(self.article.approved)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_timeout_after_log_receipt_still_finishes_once(self):
        def receipt_then_timeout(url, **kwargs):
            local_logging_callback(url, **kwargs)
            raise requests.Timeout("Response was lost after logging")

        with patch(
            "news.approval.requests.post", side_effect=receipt_then_timeout
        ), self.assertLogs("news.approval", level="WARNING"):
            response = self.api_approve()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.api_approve().status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)
        self.http.assert_not_called()

    def test_invalid_logging_acknowledgement_leaves_approval_retryable(self):
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"unexpected": "response"}'
        with patch(
            "news.approval.requests.post", return_value=response
        ), self.assertLogs("news.approval", level="WARNING"):
            result = self.api_approve()
        self.assertEqual(result.status_code, 503)
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)

    def test_reapproval_after_revisions_gets_new_event_and_notification(self):
        self.web_approve()
        self.article.refresh_from_db()
        original_event = self.article.approval_event_id
        self.client.post(
            reverse("request_revision", args=[self.article.pk]),
            {"editor_feedback": "Please clarify the date."},
        )
        self.article.refresh_from_db()
        self.assertIsNone(self.article.approval_event_id)
        self.client.force_login(self.author)
        self.client.post(
            reverse("update_article", args=[self.article.pk]),
            {"title": self.article.title, "content": "Revised article content."},
        )
        self.client.post(reverse("resubmit_article", args=[self.article.pk]))
        self.assertEqual(self.api_approve().status_code, 200)
        self.article.refresh_from_db()
        self.assertNotEqual(self.article.approval_event_id, original_event)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("Revised article content.", mail.outbox[-1].body)
        self.assertEqual(ApprovedArticleLog.objects.count(), 2)

    def test_approval_and_logging_reject_unauthorised_roles(self):
        web_url = reverse("approve_article", args=[self.article.pk])
        api_url = reverse("api_article_approve", args=[self.article.pk])
        for user in (None, self.reader, self.author):
            self.client.logout()
            if user is not None:
                self.client.force_login(user)
            response = self.client.post(web_url)
            self.assertEqual(response.status_code, 302 if user is None else 403)
            self.api.force_authenticate(user=user)
            self.assertEqual(
                self.api.post(api_url).status_code, 401 if user is None else 403
            )
            self.assertEqual(self.api.post(
                reverse("api_approved"),
                {"article_id": self.article.pk, "approval_event_id": str(uuid4())},
                format="json",
            ).status_code, 401 if user is None else 403)
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)
        self.http.assert_not_called()

    def test_logging_validates_event_and_records_it_once(self):
        event = uuid4()
        payload = {"article_id": self.article.pk, "approval_event_id": str(event)}
        url = reverse("api_approved")
        self.assertEqual(self.api.post(url, payload, format="json").status_code, 409)
        self.article.approved = True
        self.article.approval_event_id = event
        self.article.save(update_fields=["approved", "approval_event_id"])
        self.assertEqual(self.api.post(url, payload, format="json").status_code, 201)
        self.assertEqual(self.api.post(url, payload, format="json").status_code, 200)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)
        self.assertEqual(self.api.post(
            url, dict(payload, approval_event_id=str(uuid4())), format="json"
        ).status_code, 409)
        invalid_payloads = (
            {}, {"article_id": "bad"}, dict(payload, approval_event_id="bad"),
        )
        for invalid in invalid_payloads:
            response = self.api.post(url, invalid, format="json")
            self.assertEqual(response.status_code, 400)
        missing = dict(payload, article_id=self.article.pk + 10000)
        self.assertEqual(self.api.post(url, missing, format="json").status_code, 404)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_inflight_edit_does_not_approve_a_new_version(self):
        def edit_then_receive(url, **kwargs):
            article = Article.objects.get(pk=self.article.pk)
            article.content = "A newer unreviewed version."
            article.prepare_for_edit_by(self.author)
            article.save()
            return local_logging_callback(url, **kwargs)

        with patch(
            "news.approval.requests.post", side_effect=edit_then_receive
        ), self.assertLogs("news.approval", level="WARNING"):
            response = self.api_approve()
        self.assertEqual(response.status_code, 503)
        self.assertIn("changed during approval", response.data["detail"])
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.assertIsNone(self.article.approval_event_id)
        self.assertEqual(self.article.content, "A newer unreviewed version.")
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)

    def test_legacy_published_content_does_not_send_retrospective_emails(self):
        self.article.approved = True
        self.article.editor_feedback = ""
        self.article.save(update_fields=["approved", "editor_feedback"])
        self.assertEqual(self.api_approve().status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)
        self.http.assert_not_called()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ApprovalHTTPIntegrationTests(LiveServerTestCase):
    """Use real HTTP against the same application on an isolated test database."""

    def setUp(self):
        self.author = CustomUser.objects.create_user(
            username="http_approval_author", role="journalist"
        )
        self.editor = CustomUser.objects.create_user(
            username="http_approval_editor", role="editor"
        )
        self.reader = CustomUser.objects.create_user(
            username="http_approval_reader", role="reader", email="http@example.com"
        )
        self.reader.subscribed_journalists.add(self.author)
        self.article = Article.objects.create(
            title="Real HTTP approval", content="Integration test content.",
            author=self.author,
        )

    def test_website_approval_reaches_real_authenticated_logging_endpoint(self):
        self.client.force_login(self.editor)
        with self.settings(
            APPROVAL_API_URL=self.live_server_url + reverse("api_approved")
        ), patch("news.approval.requests.post", wraps=requests.post) as callback:
            response = self.client.post(
                reverse("approve_article", args=[self.article.pk])
            )
            self.assertEqual(response.status_code, 302)
            api = APIClient()
            api.force_authenticate(user=self.editor)
            self.assertEqual(api.post(
                reverse("api_article_approve", args=[self.article.pk])
            ).status_code, 200)
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 1)
        callback.assert_called_once()

    def test_concurrent_approvals_do_not_duplicate_email_or_logs(self):
        barrier = Barrier(2)
        article_id, editor_id = self.article.pk, self.editor.pk

        def approve_in_thread(_):
            close_old_connections()
            try:
                editor = CustomUser.objects.get(pk=editor_id)
                barrier.wait(timeout=5)
                return approve_article(article_id=article_id, editor=editor)
            finally:
                connections.close_all()

        with self.settings(
            APPROVAL_API_URL=self.live_server_url + reverse("api_approved")
        ), ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(approve_in_thread, range(2)))
        self.assertTrue(all(result.error is None for result in results))
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)
