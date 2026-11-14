"""Admin approvals must use the same delivery workflow as the website and API."""

from smtplib import SMTPException
from unittest.mock import patch
from uuid import uuid4

import requests
from django.contrib.admin.models import CHANGE, LogEntry
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.test import Client, LiveServerTestCase, TestCase, override_settings
from django.urls import reverse

from .models import Article, ApprovedArticleLog, CustomUser, Publisher
from .permissions_setup import create_groups_permissions
from .test_approval import local_logging_callback


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AdminArticleApprovalTests(TestCase):
    """Exercise admin action access, protected fields and delivery/retry behavior."""

    @classmethod
    def setUpTestData(cls):
        create_groups_permissions()
        cls.admin = CustomUser.objects.create_superuser(username="approval_admin")
        cls.editor = CustomUser.objects.create_user(
            username="staff_editor", role="editor", is_staff=True,
        )
        cls.group_editor = CustomUser.objects.create_user(
            username="staff_group_editor", role="reader", is_staff=True,
        )
        cls.group_editor.groups.add(Group.objects.get(name="Editor"))
        cls.staff_journalist = CustomUser.objects.create_user(
            username="staff_writer", role="journalist", is_staff=True,
        )
        cls.staff_reader = CustomUser.objects.create_user(
            username="staff_reader", role="reader", is_staff=True,
        )
        cls.staff_reader.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="news",
            codename__in=("view_article", "change_article"),
        ))
        cls.nonstaff_editor = CustomUser.objects.create_user(
            username="nonstaff_editor", role="editor",
        )
        cls.author = CustomUser.objects.create_user(
            username="article_writer", role="journalist",
        )
        cls.reader = CustomUser.objects.create_user(
            username="article_reader", role="reader", email="reader@example.com",
        )
        cls.publisher = Publisher.objects.create(
            name="Admin Approval Times", description="Approval testing.",
        )
        cls.reader.subscribed_journalists.add(cls.author)
        cls.reader.subscribed_publishers.add(cls.publisher)
        cls.article = Article.objects.create(
            title="Admin approval target", content="Full article content.",
            author=cls.author, publisher=cls.publisher, editor_feedback="Check source.",
        )
        cls.other = Article.objects.create(
            title="Other approval target", content="Another article.",
            author=cls.author, publisher=cls.publisher,
        )

    def setUp(self):
        self.client.force_login(self.admin)
        self.list_url = reverse("admin:news_article_changelist")
        self.change_url = reverse("admin:news_article_change", args=[self.article.pk])
        callback = patch(
            "news.approval.requests.post", side_effect=local_logging_callback
        )
        self.http = callback.start()
        self.addCleanup(callback.stop)

    def approve(self, *articles, client=None):
        return (client or self.client).post(self.list_url, {
            "action": "approve_selected_articles", "select_across": "0",
            "_selected_action": [article.pk for article in articles], "index": "0",
        }, follow=True)

    def edit_data(self, **overrides):
        data = {
            "title": self.article.title, "content": self.article.content,
            "author": self.author.pk, "publisher": self.publisher.pk,
            "editor_feedback": self.article.editor_feedback,
        }
        data.update(overrides)
        return data

    def test_list_offers_explicit_action_without_approving_on_get(self):
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Approve selected articles")
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)
        self.assertEqual(len(mail.outbox), 0)
        self.http.assert_not_called()

    def test_approval_notifies_and_logs_only_the_selected_article(self):
        response = self.approve(self.article)
        self.assertContains(response, "approved successfully")
        self.article.refresh_from_db()
        self.other.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertFalse(self.other.approved)
        self.assertEqual(self.article.author, self.author)
        self.assertEqual(self.article.editor_feedback, "")
        self.assertIsNotNone(self.article.approval_email_sent_at)
        receipt = ApprovedArticleLog.objects.get()
        self.assertEqual(receipt.article, self.article)
        self.assertEqual(receipt.approval_event_id, self.article.approval_event_id)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].bcc, [self.reader.email])
        self.assertIn(self.article.content, mail.outbox[0].body)
        self.http.assert_called_once()
        self.assertTrue(LogEntry.objects.filter(
            object_id=str(self.article.pk), action_flag=CHANGE,
            user=self.admin, content_type__model="article",
        ).exists())

    def test_staff_editors_and_editor_group_members_can_approve(self):
        for user, article in (
            (self.editor, self.article), (self.group_editor, self.other),
        ):
            with self.subTest(username=user.username):
                self.client.force_login(user)
                self.assertContains(
                    self.client.get(self.list_url), "Approve selected articles"
                )
                self.assertContains(self.approve(article), "approved successfully")
                article.refresh_from_db()
                self.assertTrue(article.approved)
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(ApprovedArticleLog.objects.count(), 2)

    def test_staff_without_editor_access_cannot_forge_approval_actions(self):
        for user in (self.staff_journalist, self.staff_reader):
            with self.subTest(username=user.username):
                self.client.force_login(user)
                self.assertNotContains(
                    self.client.get(self.list_url), "Approve selected articles"
                )
                self.approve(self.article)
                self.article.refresh_from_db()
                self.assertFalse(self.article.approved)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)
        self.http.assert_not_called()

    def test_nonstaff_editor_cannot_use_admin_approval(self):
        self.client.force_login(self.nonstaff_editor)
        response = self.approve(self.article)
        self.assertTrue(
            response.redirect_chain[0][0].startswith(reverse("admin:login"))
        )
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.http.assert_not_called()

    def test_approval_fields_cannot_be_set_by_admin_add_or_change_forms(self):
        protected = {"approved", "approval_event_id", "approval_email_sent_at"}
        for url in (self.change_url, reverse("admin:news_article_add")):
            with self.subTest(url=url):
                fields = self.client.get(url).context["adminform"].form.fields
                self.assertFalse(protected.intersection(fields))
                data = self.edit_data(
                    title="Forged approval" if url != self.change_url
                    else self.article.title,
                    approved="on", approval_event_id=str(uuid4()),
                    approval_email_sent_at="2026-11-13T12:00:00Z",
                )
                self.assertEqual(self.client.post(url, data).status_code, 302)
                article = Article.objects.get(title=data["title"])
                self.assertFalse(article.approved)
                self.assertIsNone(article.approval_event_id)
                self.assertIsNone(article.approval_email_sent_at)
        self.assertEqual(len(mail.outbox), 0)
        self.http.assert_not_called()

    def test_repeated_approval_does_not_duplicate_email_or_log(self):
        self.approve(self.article)
        self.article.refresh_from_db()
        event = self.article.approval_event_id
        self.assertContains(self.approve(self.article), "is already approved")
        self.article.refresh_from_db()
        self.assertEqual(self.article.approval_event_id, event)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)
        self.assertEqual(LogEntry.objects.filter(action_flag=CHANGE).count(), 1)
        self.http.assert_called_once()

    def test_historical_approved_article_does_not_send_retrospective_email(self):
        self.article.approved = True
        self.article.save(update_fields=["approved"])
        self.assertContains(self.approve(self.article), "is already approved")
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(ApprovedArticleLog.objects.count(), 0)
        self.http.assert_not_called()

    def test_email_failure_shows_warning_and_retry_finishes_approval(self):
        with patch(
            "news.approval.EmailMessage.send", side_effect=SMTPException("Offline")
        ), self.assertLogs("news.approval", level="WARNING"):
            response = self.approve(self.article)
        self.assertContains(response, "could not send subscriber notifications")
        self.article.refresh_from_db()
        event = self.article.approval_event_id
        self.assertFalse(self.article.approved)
        self.assertIsNone(self.article.approval_email_sent_at)
        self.http.assert_not_called()
        self.assertContains(self.approve(self.article), "approved successfully")
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(self.article.approval_event_id, event)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_logging_retry_preserves_event_without_resending_email(self):
        self.http.side_effect = requests.ConnectionError("Offline")
        with self.assertLogs("news.approval", level="WARNING"):
            response = self.approve(self.article)
        self.assertContains(response, "Approval logging could not be completed")
        self.article.refresh_from_db()
        event = self.article.approval_event_id
        self.assertFalse(self.article.approved)
        self.assertIsNotNone(self.article.approval_email_sent_at)
        self.assertEqual(len(mail.outbox), 1)
        self.http.side_effect = local_logging_callback
        self.assertContains(self.approve(self.article), "approved successfully")
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(self.article.approval_event_id, event)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_failed_batch_item_does_not_prevent_other_selected_approvals(self):
        def fail_first(url, **kwargs):
            if kwargs["json"]["article_id"] == self.article.pk:
                raise requests.ConnectionError("First item offline")
            return local_logging_callback(url, **kwargs)

        self.http.side_effect = fail_first
        with self.assertLogs("news.approval", level="WARNING"):
            response = self.approve(self.article, self.other)
        self.assertContains(response, "Approval logging could not be completed")
        self.assertContains(response, "approved successfully")
        self.article.refresh_from_db()
        self.other.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.assertTrue(self.other.approved)
        self.assertEqual(ApprovedArticleLog.objects.get().article, self.other)

    def test_admin_published_edit_preserves_publication_and_delivery_metadata(self):
        self.approve(self.article)
        self.article.refresh_from_db()
        state = self.article.approval_event_id, self.article.approval_email_sent_at
        response = self.client.post(self.change_url, self.edit_data(
            content="Edited by an administrator.", approved="",
        ))
        self.assertEqual(response.status_code, 302)
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertEqual(self.article.content, "Edited by an administrator.")
        self.assertEqual(
            (self.article.approval_event_id, self.article.approval_email_sent_at), state
        )
        self.assertEqual(len(mail.outbox), 1)
        self.http.assert_called_once()

    def test_editing_failed_attempt_starts_new_delivery_for_changed_content(self):
        self.http.side_effect = requests.ConnectionError("Offline")
        with self.assertLogs("news.approval", level="WARNING"):
            self.approve(self.article)
        self.article.refresh_from_db()
        old_event = self.article.approval_event_id
        response = self.client.post(self.change_url, self.edit_data(
            content="New content that needs a fresh notification.",
        ))
        self.assertEqual(response.status_code, 302)
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.assertIsNone(self.article.approval_event_id)
        self.assertIsNone(self.article.approval_email_sent_at)
        self.http.side_effect = local_logging_callback
        self.approve(self.article)
        self.article.refresh_from_db()
        self.assertTrue(self.article.approved)
        self.assertNotEqual(self.article.approval_event_id, old_event)
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn(self.article.content, mail.outbox[-1].body)
        self.assertEqual(ApprovedArticleLog.objects.count(), 1)

    def test_admin_approval_post_requires_csrf(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.admin)
        response = self.approve(self.article, client=browser)
        self.assertEqual(response.status_code, 403)
        self.article.refresh_from_db()
        self.assertFalse(self.article.approved)
        self.http.assert_not_called()


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AdminApprovalHTTPTests(LiveServerTestCase):
    """The admin action must commit before its real HTTP logging callback."""

    def test_admin_approval_reaches_real_api_without_an_outer_edit_transaction(self):
        admin = CustomUser.objects.create_superuser(username="http_admin_approval")
        author = CustomUser.objects.create_user(
            username="http_admin_author", role="journalist",
        )
        reader = CustomUser.objects.create_user(
            username="http_admin_reader", role="reader", email="http@example.com",
        )
        reader.subscribed_journalists.add(author)
        article = Article.objects.create(
            title="Real admin HTTP approval", content="Test callback.", author=author,
        )
        self.client.force_login(admin)
        with self.settings(
            APPROVAL_API_URL=self.live_server_url + reverse("api_approved")
        ), patch("news.approval.requests.post", wraps=requests.post) as callback:
            response = self.client.post(reverse("admin:news_article_changelist"), {
                "action": "approve_selected_articles", "select_across": "0",
                "_selected_action": [article.pk], "index": "0",
            }, follow=True)
        self.assertContains(response, "approved successfully")
        article.refresh_from_db()
        self.assertTrue(article.approved)
        self.assertIsNotNone(article.approval_email_sent_at)
        self.assertEqual(ApprovedArticleLog.objects.get().approval_event_id,
                         article.approval_event_id)
        self.assertEqual(len(mail.outbox), 1)
        callback.assert_called_once()
