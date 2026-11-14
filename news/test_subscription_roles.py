"""Regression tests for subscription roles, admin edits, and legacy cleanup."""

from io import StringIO

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.db import transaction
from django.test import RequestFactory, TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from .admin import CustomUserAdmin
from .forms import CustomUserAdminForm
from .models import Article, CustomUser, Newsletter, Publisher


class SubscriptionRoleTests(TestCase):
    """Only readers may subscribe, and journalist targets must keep that role."""

    @classmethod
    def setUpTestData(cls):
        cls.reader = CustomUser.objects.create_user(
            username="role_reader", role="reader"
        )
        cls.other_reader = CustomUser.objects.create_user(
            username="role_other_reader", role="reader"
        )
        cls.journalist = CustomUser.objects.create_user(
            username="role_journalist", role="journalist"
        )
        cls.other_journalist = CustomUser.objects.create_user(
            username="role_other_journalist", role="journalist"
        )
        cls.editor = CustomUser.objects.create_user(
            username="role_editor", role="editor"
        )
        cls.administrator = CustomUser.objects.create_superuser(username="role_admin")
        cls.publisher = Publisher.objects.create(
            name="Subscription roles", description="Test"
        )
        cls.article = Article.objects.create(
            title="Content preserved on role changes", content="Original content",
            author=cls.journalist, approved=True,
        )
        cls.newsletter = Newsletter.objects.create(
            title="Preserved newsletter", description="Original description",
            author=cls.journalist,
        )
        cls.newsletter.articles.add(cls.article)

    def assert_invalid_add(self, manager, *objects):
        # A failed pre_add signal rolls back the related manager's transaction.
        with self.assertRaises(ValidationError), transaction.atomic():
            manager.add(*objects)

    def test_readers_can_add_and_remove_subscriptions_in_both_directions(self):
        self.reader.subscribed_publishers.add(self.publisher)
        self.reader.subscribed_journalists.add(self.journalist)
        self.publisher.subscribers.add(self.other_reader)
        self.journalist.journalist_subscribers.add(self.other_reader)
        for reader in (self.reader, self.other_reader):
            self.assertEqual(reader.subscribed_publishers.get(), self.publisher)
            self.assertEqual(reader.subscribed_journalists.get(), self.journalist)
        self.reader.subscribed_publishers.remove(self.publisher)
        self.journalist.journalist_subscribers.remove(self.reader)
        self.assertFalse(self.reader.subscribed_publishers.exists())
        self.assertFalse(self.reader.subscribed_journalists.exists())
        self.assertTrue(self.other_reader.subscribed_publishers.exists())
        self.assertTrue(self.other_reader.subscribed_journalists.exists())

    def test_nonreaders_cannot_add_either_type_of_subscription(self):
        for user in (self.journalist, self.editor, self.administrator):
            with self.subTest(role=user.role):
                self.assert_invalid_add(user.subscribed_publishers, self.publisher)
                self.assert_invalid_add(
                    user.subscribed_journalists, self.other_journalist
                )
                self.assertFalse(user.subscribed_publishers.exists())
                self.assertFalse(user.subscribed_journalists.exists())

    def test_journalist_targets_must_be_journalists_and_invalid_batch_is_atomic(self):
        self.reader.subscribed_journalists.add(self.journalist)
        for target in (self.reader, self.other_reader, self.editor, self.administrator):
            with self.subTest(target=target.username):
                self.assert_invalid_add(self.reader.subscribed_journalists, target)
        with self.assertRaises(ValidationError), transaction.atomic():
            self.reader.subscribed_journalists.set([self.other_journalist, self.editor])
        self.assertEqual(self.reader.subscribed_journalists.get(), self.journalist)

    def test_reverse_publisher_add_rejects_nonreaders_without_partial_changes(self):
        self.assert_invalid_add(self.publisher.subscribers, self.reader, self.editor)
        self.assertFalse(self.publisher.subscribers.exists())

    def test_reverse_journalist_add_checks_both_subscriber_and_target_roles(self):
        self.assert_invalid_add(
            self.journalist.journalist_subscribers, self.reader, self.editor
        )
        self.assertFalse(self.journalist.journalist_subscribers.exists())
        for target in (self.reader, self.editor):
            self.assert_invalid_add(target.journalist_subscribers, self.other_reader)
            self.assertFalse(target.journalist_subscribers.exists())

    def test_validation_uses_saved_roles_even_when_python_instances_are_stale(self):
        CustomUser.objects.filter(pk=self.reader.pk).update(role="journalist")
        self.assert_invalid_add(self.reader.subscribed_publishers, self.publisher)
        self.assert_invalid_add(self.reader.subscribed_journalists, self.journalist)
        CustomUser.objects.filter(pk=self.journalist.pk).update(role="editor")
        self.assert_invalid_add(
            self.journalist.journalist_subscribers, self.other_reader
        )

    def test_leaving_reader_role_clears_only_own_subscriptions(self):
        for reader in (self.reader, self.other_reader):
            reader.subscribed_publishers.add(self.publisher)
            reader.subscribed_journalists.add(self.journalist)
        self.reader.role = "journalist"
        self.reader.save(update_fields=["role"])
        self.assertFalse(self.reader.subscribed_publishers.exists())
        self.assertFalse(self.reader.subscribed_journalists.exists())
        self.assertEqual(self.other_reader.subscribed_publishers.get(), self.publisher)
        self.assertEqual(
            self.other_reader.subscribed_journalists.get(), self.journalist
        )
        self.reader.role = "reader"
        self.reader.save()
        self.assertFalse(self.reader.subscribed_publishers.exists())
        self.assertFalse(self.reader.subscribed_journalists.exists())

    def test_leaving_journalist_role_removes_incoming_links_but_keeps_content(self):
        for reader in (self.reader, self.other_reader):
            reader.subscribed_publishers.add(self.publisher)
            reader.subscribed_journalists.add(self.journalist, self.other_journalist)
        self.journalist.role = "editor"
        self.journalist.save()
        self.assertFalse(self.journalist.journalist_subscribers.exists())
        for reader in (self.reader, self.other_reader):
            self.assertEqual(reader.subscribed_journalists.get(), self.other_journalist)
            self.assertEqual(reader.subscribed_publishers.get(), self.publisher)
        self.article.refresh_from_db()
        self.newsletter.refresh_from_db()
        self.assertEqual(self.article.author, self.journalist)
        self.assertTrue(self.article.approved)
        self.assertEqual(self.article.content, "Original content")
        self.assertEqual(self.newsletter.author, self.journalist)
        self.assertEqual(self.newsletter.articles.get(), self.article)

    def test_saving_other_fields_does_not_use_unsaved_role(self):
        self.reader.subscribed_publishers.add(self.publisher)
        self.reader.subscribed_journalists.add(self.journalist)
        self.reader.role = "editor"
        self.reader.first_name = "Updated"
        self.reader.save(update_fields=["first_name"])
        self.reader.refresh_from_db()
        self.assertEqual(self.reader.role, "reader")
        self.assertEqual(self.reader.subscribed_publishers.get(), self.publisher)
        self.assertEqual(self.reader.subscribed_journalists.get(), self.journalist)

    def admin_form(self, user, role, publishers, journalists):
        form_type = forms.modelform_factory(
            CustomUser, form=CustomUserAdminForm, fields=(
                "role", "subscribed_publishers", "subscribed_journalists",
            ),
        )
        return form_type({
            "role": role, "subscribed_publishers": [obj.pk for obj in publishers],
            "subscribed_journalists": [obj.pk for obj in journalists],
        }, instance=user)

    def test_admin_role_change_clears_old_selections_without_a_server_error(self):
        self.reader.subscribed_publishers.add(self.publisher)
        self.reader.subscribed_journalists.add(self.journalist)
        form = self.admin_form(
            self.reader, "journalist", [self.publisher], [self.journalist]
        )
        self.assertTrue(form.is_valid(), form.errors)
        user = form.save(commit=False)
        model_admin = CustomUserAdmin(CustomUser, admin.site)
        self.assertIs(model_admin.form, CustomUserAdminForm)
        request = RequestFactory().post("/admin/news/customuser/")
        model_admin.save_model(request, user, form, change=True)
        model_admin.save_related(request, form, [], change=True)
        user.refresh_from_db()
        self.assertEqual(user.role, "journalist")
        self.assertFalse(user.subscribed_publishers.exists())
        self.assertFalse(user.subscribed_journalists.exists())
        self.assertEqual(user.groups.get().name, "Journalist")

    def test_admin_form_filters_and_rejects_nonjournalist_targets(self):
        form = self.admin_form(self.reader, "reader", [self.publisher], [self.editor])
        self.assertNotIn(self.editor, form.fields["subscribed_journalists"].queryset)
        self.assertFalse(form.is_valid())
        self.assertIn("subscribed_journalists", form.errors)
        valid = self.admin_form(
            self.reader, "reader", [self.publisher], [self.journalist]
        )
        self.assertTrue(valid.is_valid(), valid.errors)
        user = valid.save()
        self.assertEqual(user.subscribed_publishers.get(), self.publisher)
        self.assertEqual(user.subscribed_journalists.get(), self.journalist)

    def test_cleanup_command_repairs_legacy_links_and_preserves_valid_ones(self):
        publishers = CustomUser.subscribed_publishers.through
        journalists = CustomUser.subscribed_journalists.through
        self.reader.subscribed_publishers.add(self.publisher)
        self.reader.subscribed_journalists.add(self.journalist)
        # Direct through-table inserts simulate legacy imports that skip signals.
        publishers.objects.create(customuser=self.editor, publisher=self.publisher)
        journalists.objects.create(
            from_customuser=self.editor, to_customuser=self.journalist
        )
        journalists.objects.create(
            from_customuser=self.reader, to_customuser=self.editor
        )
        output = StringIO()
        call_command("cleanup_subscriptions", stdout=output)
        self.assertIn("1 invalid publisher", output.getvalue())
        self.assertIn("2 invalid journalist", output.getvalue())
        self.assertEqual(publishers.objects.count(), 1)
        self.assertEqual(journalists.objects.count(), 1)
        self.assertEqual(self.reader.subscribed_publishers.get(), self.publisher)
        self.assertEqual(self.reader.subscribed_journalists.get(), self.journalist)
        output = StringIO()
        call_command("cleanup_subscriptions", stdout=output)
        self.assertIn("0 invalid publisher", output.getvalue())
        self.assertIn("0 invalid journalist", output.getvalue())

    def test_subscribed_article_api_is_reader_only(self):
        self.reader.subscribed_journalists.add(self.journalist)
        api = APIClient()
        endpoint = reverse("api_subscribed_articles")
        response = api.get(endpoint)
        self.assertEqual(response.status_code, 401)
        for user in (self.editor, self.journalist, self.administrator):
            api.force_authenticate(user=user)
            self.assertEqual(api.get(endpoint).status_code, 403)
        api.force_authenticate(user=self.reader)
        response = api.get(endpoint)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [self.article.pk])
