"""Regression tests for role permissions and membership synchronization."""

from io import StringIO

from django import forms
from django.contrib import admin
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.test import RequestFactory, TestCase

from .admin import CustomUserAdmin
from .models import CustomUser
from .permissions_setup import create_groups_permissions


class RolePermissionsTests(TestCase):
    """The configured permissions must reflect the supported role operations."""

    @classmethod
    def setUpTestData(cls):
        create_groups_permissions()

    def test_each_role_has_the_intended_permissions(self):
        expected = {
            "reader": {"view_article", "view_newsletter", "view_publisher"},
            "journalist": {
                "add_article", "view_article", "change_article", "delete_article",
                "add_newsletter", "view_newsletter", "change_newsletter",
                "delete_newsletter", "view_publisher",
            },
            "editor": {
                "view_article", "change_article", "delete_article",
                "add_newsletter", "view_newsletter", "change_newsletter",
                "delete_newsletter", "add_publisher", "view_publisher",
            },
        }
        for role, permissions in expected.items():
            with self.subTest(role=role):
                user = CustomUser.objects.create_user(username=role, role=role)
                self.assertSetEqual(user.get_all_permissions(), {
                    "news." + codename for codename in permissions
                })
                self.assertFalse(user.is_staff)

    def test_setup_replaces_stale_permissions_and_is_repeatable(self):
        editor = Group.objects.get(name="Editor")
        editor.permissions.add(Permission.objects.get(
            content_type__app_label="news", codename="add_article"
        ))
        create_groups_permissions()
        first = set(editor.permissions.values_list("pk", flat=True))
        create_groups_permissions()
        self.assertSetEqual(first, set(editor.permissions.values_list("pk", flat=True)))
        self.assertFalse(editor.permissions.filter(codename="add_article").exists())
        self.assertTrue(editor.permissions.filter(codename="add_newsletter").exists())
        self.assertTrue(editor.permissions.filter(codename="add_publisher").exists())

    def test_permission_lookup_does_not_include_other_apps(self):
        other_type = ContentType.objects.get_for_model(Group)
        unrelated = Permission.objects.create(
            content_type=other_type, codename="add_newsletter", name="Unrelated action"
        )
        create_groups_permissions()
        self.assertFalse(unrelated.group_set.exists())

    def test_role_changes_remove_old_permissions_and_preserve_unrelated_groups(self):
        user = CustomUser.objects.create_user(username="changing", role="journalist")
        unrelated = Group.objects.create(name="Other project group")
        user.groups.add(unrelated)
        self.assertTrue(user.has_perm("news.add_article"))
        for role, group_name in (("editor", "Editor"), ("reader", "Reader")):
            user.role = role
            user.save(update_fields=["role"])
            self.assertSetEqual(
                set(user.groups.values_list("name", flat=True)),
                {group_name, unrelated.name},
            )
            self.assertFalse(user.has_perm("news.add_article"))
            self.assertEqual(user.has_perm("news.add_publisher"), role == "editor")
        user.role = "journalist"
        user.save()
        self.assertTrue(user.has_perm("news.add_article"))
        self.assertFalse(user.has_perm("news.add_publisher"))

    def test_unsaved_role_is_not_used_when_saving_another_field(self):
        user = CustomUser.objects.create_user(username="partial", role="reader")
        user.role = "editor"
        user.first_name = "Updated"
        user.save(update_fields=["first_name"])
        user.refresh_from_db()
        self.assertEqual(user.role, "reader")
        self.assertSetEqual(set(user.groups.values_list("name", flat=True)), {"Reader"})

    def test_superuser_without_a_role_does_not_create_an_empty_group(self):
        user = CustomUser.objects.create_superuser(username="roleless_admin")
        self.assertFalse(Group.objects.filter(name="").exists())
        self.assertFalse(user.groups.exists())
        self.assertTrue(user.has_perm("news.add_publisher"))

    def test_command_repairs_existing_memberships_and_keeps_custom_groups(self):
        user = CustomUser.objects.create_user(username="legacy", role="reader")
        unrelated = Group.objects.create(name="Keep this group")
        # Bulk updates bypass model signals, as can happen in old imported data.
        CustomUser.objects.filter(pk=user.pk).update(role="editor")
        user.groups.add(Group.objects.get(name="Journalist"), unrelated)
        for _ in range(2):
            call_command("setup_roles", stdout=StringIO())
            user.refresh_from_db()
            self.assertSetEqual(
                set(user.groups.values_list("name", flat=True)),
                {"Editor", unrelated.name},
            )
            fresh_user = CustomUser.objects.get(pk=user.pk)
            self.assertTrue(fresh_user.has_perm("news.add_publisher"))
            self.assertTrue(fresh_user.has_perm("news.add_newsletter"))
            self.assertFalse(fresh_user.has_perm("news.add_article"))

    def test_admin_role_edit_remains_correct_after_saving_group_form_fields(self):
        user = CustomUser.objects.create_user(username="admin_edit", role="journalist")
        unrelated = Group.objects.create(name="Admin custom group")
        form_type = forms.modelform_factory(CustomUser, fields=("role", "groups"))
        form = form_type({
            "role": "reader",
            "groups": [Group.objects.get(name="Journalist").pk, unrelated.pk],
        }, instance=user)
        self.assertTrue(form.is_valid(), form.errors)
        changed_user = form.save(commit=False)
        model_admin = CustomUserAdmin(CustomUser, admin.site)
        request = RequestFactory().post("/admin/news/customuser/")
        model_admin.save_model(request, changed_user, form, change=True)
        model_admin.save_related(request, form, [], change=True)
        self.assertSetEqual(
            set(changed_user.groups.values_list("name", flat=True)),
            {"Reader", unrelated.name},
        )
