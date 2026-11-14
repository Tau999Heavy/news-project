"""Regression tests for additional editorial access through the Editor group."""

from io import StringIO
from unittest.mock import patch

from django import forms
from django.contrib import admin
from django.contrib.auth.models import AnonymousUser, Group
from django.core.management import call_command
from django.test import Client, RequestFactory, TestCase, override_settings
from django.urls import reverse
from rest_framework.test import APIClient

from .admin import CustomUserAdmin
from .forms import CustomUserAdminForm, PublisherForm
from .models import Article, ApprovedArticleLog, CustomUser, Newsletter, Publisher
from .permissions_setup import create_groups_permissions
from .test_approval import local_logging_callback


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class EditorGroupAccessTests(TestCase):
    """The Editor role and group share editorial access without granting staff."""

    @classmethod
    def setUpTestData(cls):
        create_groups_permissions()
        cls.editor_group = Group.objects.get(name="Editor")
        cls.group_reader = CustomUser.objects.create_user(
            username="group_reader", role="reader"
        )
        cls.group_writer = CustomUser.objects.create_user(
            username="group_writer", role="journalist"
        )
        for user in (cls.group_reader, cls.group_writer):
            user.groups.add(cls.editor_group)
        cls.reader = CustomUser.objects.create_user(
            username="plain_reader", role="reader"
        )
        cls.author = CustomUser.objects.create_user(
            username="plain_author", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="role_editor", role="editor"
        )
        cls.publisher = Publisher.objects.create(
            name="Group publisher", description="Test"
        )
        cls.publisher.journalists.add(cls.author)
        cls.pending = Article.objects.create(
            title="Another author's pending article", content="Original pending body",
            author=cls.author,
        )
        cls.published = Article.objects.create(
            title="Another author's published article",
            content="Original published body",
            author=cls.author, approved=True,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Another author's newsletter", description="Original description",
            author=cls.author,
        )
        cls.newsletter.articles.add(cls.published)

    def setUp(self):
        self.api = APIClient()

    def test_group_members_gain_editor_access_without_staff_or_superuser_status(self):
        for user in (self.group_reader, self.group_writer, self.editor):
            self.assertTrue(user.has_editor_access)
            self.assertFalse(user.is_staff)
            self.assertFalse(user.is_superuser)
            self.assertTrue(self.pending.can_be_edited_by(user))
            self.assertTrue(self.newsletter.can_be_deleted_by(user))
        self.assertFalse(self.reader.has_editor_access)
        self.assertFalse(self.author.has_editor_access)
        self.assertFalse(self.pending.can_be_edited_by(AnonymousUser()))

    def test_navigation_shows_editor_links_and_only_one_newsletter_create_link(self):
        for user in (self.group_reader, self.group_writer):
            self.client.force_login(user)
            response = self.client.get(reverse("home"))
            self.assertContains(response, 'href="' + reverse("review_articles") + '"')
            self.assertContains(response, 'href="' + reverse("create_publisher") + '"')
            self.assertContains(
                response, 'href="' + reverse("create_newsletter") + '"', count=1
            )
            self.assertNotContains(response, 'href="/admin/"')

    def test_group_members_can_open_all_editorial_forms(self):
        urls = (
            reverse("review_articles"), reverse("create_publisher"),
            reverse("create_newsletter"),
            reverse("request_revision", args=[self.pending.pk]),
            reverse("update_article", args=[self.pending.pk]),
            reverse("delete_article", args=[self.pending.pk]),
            reverse("update_newsletter", args=[self.newsletter.pk]),
            reverse("delete_newsletter", args=[self.newsletter.pk]),
        )
        for user in (self.group_reader, self.group_writer):
            self.client.force_login(user)
            for url in urls:
                with self.subTest(user=user.username, url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)

    def test_group_journalist_edits_use_editorial_status_and_redirects(self):
        self.client.force_login(self.group_writer)
        url = reverse("update_article", args=[self.published.pk])
        page = self.client.get(url)
        self.assertFalse(page.context["journalist_edit_needs_review"])
        response = self.client.post(url, {
            "title": "Editorial group edit", "content": "Updated published body",
        })
        self.assertRedirects(
            response, reverse("article_detail", args=[self.published.pk])
        )
        self.published.refresh_from_db()
        self.assertTrue(self.published.approved)
        self.assertEqual(self.published.author, self.author)
        self.assertEqual(self.published.content, "Updated published body")

    def test_group_member_can_request_revisions(self):
        self.client.force_login(self.group_reader)
        response = self.client.post(
            reverse("request_revision", args=[self.pending.pk]),
            {"editor_feedback": "Verify this source."},
        )
        self.assertRedirects(response, reverse("review_articles"))
        self.pending.refresh_from_db()
        self.assertEqual(self.pending.editor_feedback, "Verify this source.")
        self.assertFalse(self.pending.approved)

    def test_website_and_api_approvals_accept_group_only_editors_and_log(self):
        for user, interface in (
            (self.group_reader, "website"), (self.group_writer, "api"),
        ):
            article = Article.objects.create(
                title="Group approval", content="Approval content", author=self.author
            )
            with patch(
                "news.approval.requests.post", side_effect=local_logging_callback
            ):
                if interface == "website":
                    self.client.force_login(user)
                    response = self.client.post(
                        reverse("approve_article", args=[article.pk])
                    )
                    self.assertRedirects(response, reverse("review_articles"))
                else:
                    self.api.force_authenticate(user=user)
                    response = self.api.post(
                        reverse("api_article_approve", args=[article.pk])
                    )
                    self.assertEqual(response.status_code, 200)
            article.refresh_from_db()
            self.assertTrue(article.approved)
            self.assertTrue(ApprovedArticleLog.objects.filter(
                article=article, approval_event_id=article.approval_event_id
            ).exists())

    def test_api_group_editors_can_update_other_authors_on_both_routes(self):
        for user in (self.group_reader, self.group_writer):
            self.api.force_authenticate(user=user)
            for route in ("api_article_detail", "api_article_manage"):
                for method in ("put", "patch"):
                    response = getattr(self.api, method)(
                        reverse(route, args=[self.published.pk]),
                        {"title": "API group edit", "content": "Edited through API"},
                        format="json",
                    )
                    self.assertEqual(response.status_code, 200, response.data)
                    self.published.refresh_from_db()
                    self.assertTrue(self.published.approved)
                    self.assertEqual(self.published.author, self.author)

    def test_group_editors_can_delete_articles_on_website_and_api(self):
        for user in (self.group_reader, self.group_writer):
            self.client.force_login(user)
            self.api.force_authenticate(user=user)
            for route in ("delete_article", "api_article_detail", "api_article_manage"):
                article = Article.objects.create(
                    title="Group deletion", content="Temporary", author=self.author
                )
                url = reverse(route, args=[article.pk])
                if route == "delete_article":
                    response = self.client.post(url)
                    self.assertRedirects(response, reverse("review_articles"))
                else:
                    self.assertEqual(self.api.delete(url).status_code, 204)
                self.assertFalse(Article.objects.filter(pk=article.pk).exists())

    def test_group_editors_can_create_edit_and_delete_newsletters(self):
        self.client.force_login(self.group_reader)
        response = self.client.post(reverse("create_newsletter"), {
            "title": "Group-created newsletter", "description": "Test collection",
            "articles": [self.published.pk],
        })
        self.assertRedirects(response, reverse("newsletters"))
        created = Newsletter.objects.get(title="Group-created newsletter")
        self.assertEqual(created.author, self.group_reader)
        self.client.force_login(self.group_writer)
        response = self.client.post(reverse("update_newsletter", args=[created.pk]), {
            "title": "Edited by another group member", "description": "Updated",
            "articles": [self.published.pk],
        })
        self.assertRedirects(response, reverse("newsletter_detail", args=[created.pk]))
        created.refresh_from_db()
        self.assertEqual(created.author, self.group_reader)
        response = self.client.post(reverse("delete_newsletter", args=[created.pk]))
        self.assertRedirects(response, reverse("newsletters"))
        self.assertTrue(Article.objects.filter(pk=self.published.pk).exists())

    def test_publisher_creation_accepts_editor_group_members_as_staff_assignments(self):
        form = PublisherForm()
        self.assertIn(self.group_reader, form.fields["editors"].queryset)
        self.assertIn(self.group_writer, form.fields["editors"].queryset)
        self.assertNotIn(self.reader, form.fields["editors"].queryset)
        self.client.force_login(self.group_reader)
        response = self.client.post(reverse("create_publisher"), {
            "name": "Group-managed publisher", "description": "Created by group editor",
            "editors": [self.group_reader.pk, self.group_writer.pk],
            "journalists": [self.author.pk],
        })
        self.assertRedirects(response, reverse("publishers"))
        publisher = Publisher.objects.get(name="Group-managed publisher")
        self.assertSetEqual(set(publisher.editors.all()), {
            self.group_reader, self.group_writer,
        })

    def test_ordinary_roles_and_other_group_names_remain_blocked(self):
        target = Article.objects.create(
            title="Not owned by the ordinary journalist", content="Protected body",
            author=self.group_writer, approved=True,
        )
        unrelated = Group.objects.create(name="Editorial readers")
        self.reader.groups.add(unrelated)
        for user in (self.reader, self.author):
            self.client.force_login(user)
            self.api.force_authenticate(user=user)
            self.assertEqual(
                self.client.get(reverse("review_articles")).status_code, 403
            )
            self.assertEqual(self.client.post(
                reverse("approve_article", args=[self.pending.pk])
            ).status_code, 403)
            self.assertEqual(self.api.post(
                reverse("api_article_approve", args=[self.pending.pk])
            ).status_code, 403)
            self.assertEqual(self.api.patch(
                reverse("api_article_manage", args=[target.pk]),
                {"content": "Must not save"}, format="json",
            ).status_code, 403)
        self.pending.refresh_from_db()
        self.assertFalse(self.pending.approved)

    def test_removing_editor_group_revokes_extra_access_immediately(self):
        self.assertTrue(self.group_reader.has_editor_access)
        self.group_reader.groups.remove(self.editor_group)
        self.assertFalse(self.group_reader.has_editor_access)
        self.client.force_login(self.group_reader)
        self.api.force_authenticate(user=self.group_reader)
        self.assertEqual(self.client.get(reverse("review_articles")).status_code, 403)
        self.assertEqual(self.api.post(
            reverse("api_article_approve", args=[self.pending.pk])
        ).status_code, 403)
        self.assertFalse(self.pending.can_be_edited_by(self.group_reader))
        self.assertFalse(self.newsletter.can_be_deleted_by(self.group_reader))

    def test_explicit_editor_grants_survive_saves_role_changes_and_setup_command(self):
        self.group_writer.first_name = "Still an editor"
        self.group_writer.save()
        self.assertTrue(self.group_writer.has_editor_access)
        self.group_writer.role = "reader"
        self.group_writer.save(update_fields=["role"])
        call_command("setup_roles", stdout=StringIO())
        self.assertTrue(self.group_writer.has_editor_access)
        self.assertSetEqual(
            set(self.group_writer.groups.values_list("name", flat=True)),
            {"Reader", "Editor"},
        )

    def save_admin_groups(self, user, role, groups):
        form_type = forms.modelform_factory(
            CustomUser, form=CustomUserAdminForm,
            fields=(
                "role", "groups", "subscribed_publishers", "subscribed_journalists",
            ),
        )
        form = form_type({"role": role, "groups": [group.pk for group in groups]},
                         instance=user)
        self.assertTrue(form.is_valid(), form.errors)
        changed = form.save(commit=False)
        model_admin = CustomUserAdmin(CustomUser, admin.site)
        request = RequestFactory().post("/admin/news/customuser/")
        model_admin.save_model(request, changed, form, change=True)
        model_admin.save_related(request, form, [], change=True)
        return changed

    def test_admin_can_grant_and_revoke_editor_group_without_changing_base_role(self):
        user = self.save_admin_groups(self.reader, "reader", [self.editor_group])
        self.assertTrue(user.has_editor_access)
        self.assertEqual(user.role, "reader")
        user.first_name = "Saved afterwards"
        user.save()
        self.assertTrue(user.has_editor_access)
        user = self.save_admin_groups(user, "reader", [])
        self.assertFalse(user.has_editor_access)
        self.assertEqual(user.groups.get().name, "Reader")

    def test_changing_away_from_editor_role_removes_its_automatic_editor_group(self):
        user = self.save_admin_groups(self.editor, "reader", [self.editor_group])
        self.assertFalse(user.has_editor_access)
        self.assertEqual(user.groups.get().name, "Reader")

    def test_group_membership_does_not_grant_article_creation_to_readers(self):
        self.client.force_login(self.group_reader)
        self.api.force_authenticate(user=self.group_reader)
        self.assertEqual(self.client.get(reverse("create_article")).status_code, 403)
        self.assertEqual(self.api.post(reverse("api_articles"), {
            "title": "Reader must not create", "content": "Test",
        }, format="json").status_code, 403)
        self.api.force_authenticate(user=self.group_writer)
        response = self.api.post(reverse("api_articles"), {
            "title": "Still needs membership", "content": "Test",
            "publisher": self.publisher.pk,
        }, format="json")
        self.assertEqual(response.status_code, 400)
        response = self.api.patch(
            reverse("api_article_detail", args=[self.published.pk]),
            {"publisher": self.publisher.pk}, format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)

    def test_inactive_group_member_cannot_approve(self):
        self.group_reader.is_active = False
        self.group_reader.save(update_fields=["is_active"])
        self.assertFalse(self.group_reader.has_editor_access)
        self.api.force_authenticate(user=self.group_reader)
        self.assertEqual(self.api.post(
            reverse("api_article_approve", args=[self.pending.pk])
        ).status_code, 403)

    def test_registration_cannot_assign_editor_group_through_extra_post_fields(self):
        response = Client().post(reverse("register"), {
            "username": "unprivileged_registration", "email": "group-test@example.com",
            "role": "reader", "groups": [self.editor_group.pk],
            "password1": "Registration-account-pass-42!",
            "password2": "Registration-account-pass-42!",
        })
        self.assertRedirects(response, reverse("login"))
        user = CustomUser.objects.get(username="unprivileged_registration")
        self.assertFalse(user.has_editor_access)
        self.assertEqual(user.groups.get().name, "Reader")
