"""Exercise real admin account forms and their password/role interactions."""

from urllib.parse import urljoin

from django.contrib.auth.models import Group
from django.test import Client, TestCase
from django.urls import reverse

from .models import CustomUser, Publisher


class AdminUserPasswordTests(TestCase):
    """Admin creation, ordinary edits and password changes keep valid hashes."""

    password = "Initial-admin-test-password-42!"
    replacement = "Mountain-Cobalt-Sparrow-57!"

    @classmethod
    def setUpTestData(cls):
        cls.admin = CustomUser.objects.create_superuser(
            username="password_admin", password=cls.password,
            email="password-admin@example.com",
        )
        cls.reader = CustomUser.objects.create_user(
            username="password_reader", password=cls.password, role="reader",
            email="password-reader@example.com",
        )
        cls.journalist = CustomUser.objects.create_user(
            username="password_writer", role="journalist",
        )
        cls.publisher = Publisher.objects.create(
            name="Password Test Times", description="Admin form testing.",
        )
        cls.reader.subscribed_publishers.add(cls.publisher)
        cls.reader.subscribed_journalists.add(cls.journalist)

    def setUp(self):
        self.client.force_login(self.admin)
        self.add_url = reverse("admin:news_customuser_add")
        self.change_url = reverse(
            "admin:news_customuser_change", args=[self.reader.pk]
        )
        self.password_url = reverse(
            "admin:auth_user_password_change", args=[self.reader.pk]
        )

    def add_data(self, username="new_admin_reader", **overrides):
        data = {
            "username": username, "email": username + "@example.com",
            "role": "reader", "usable_password": "true",
            "password1": self.password, "password2": self.password,
        }
        data.update(overrides)
        return data

    def change_data(self, **overrides):
        data = {
            "username": self.reader.username, "email": self.reader.email,
            "role": self.reader.role, "first_name": "Updated in admin",
            "is_active": "on",
            "groups": list(self.reader.groups.values_list("pk", flat=True)),
            "subscribed_publishers": [self.publisher.pk],
            "subscribed_journalists": [self.journalist.pk],
            "date_joined_0": self.reader.date_joined.strftime("%Y-%m-%d"),
            "date_joined_1": self.reader.date_joined.strftime("%H:%M:%S"),
        }
        data.update(overrides)
        return data

    def assert_password_works(self, user, password):
        user.refresh_from_db()
        self.assertNotEqual(user.password, password)
        self.assertTrue(user.check_password(password))
        browser = Client()
        self.assertRedirects(browser.post(reverse("login"), {
            "username": user.username, "password": password,
        }), reverse("home"))

    def test_add_page_has_password_confirmation_and_news_role_fields(self):
        response = self.client.get(self.add_url)
        self.assertEqual(response.status_code, 200)
        fields = response.context["adminform"].form.fields
        self.assertTrue({"password1", "password2", "email", "role"} <= fields.keys())
        self.assertNotIn("password", fields)

    def test_admin_can_create_each_role_with_a_hashed_working_password(self):
        for role in ("reader", "journalist", "editor"):
            with self.subTest(role=role):
                username = "admin_created_" + role
                response = self.client.post(
                    self.add_url, self.add_data(username, role=role)
                )
                self.assertEqual(response.status_code, 302)
                user = CustomUser.objects.get(username=username)
                self.assert_password_works(user, self.password)
                self.assertEqual(user.role, role)
                self.assertEqual(user.groups.get().name, role.title())
                self.assertFalse(user.is_staff)
                self.assertFalse(user.is_superuser)

    def test_invalid_creation_passwords_do_not_create_an_account(self):
        cases = (
            {"password2": "Different-password-42!"},
            {"password1": "123", "password2": "123"},
            {"password1": "", "password2": ""},
        )
        for index, changes in enumerate(cases):
            with self.subTest(index=index):
                username = "invalid_admin_password_" + str(index)
                response = self.client.post(
                    self.add_url, self.add_data(username, **changes)
                )
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["adminform"].form.errors)
                self.assertFalse(CustomUser.objects.filter(username=username).exists())

    def test_admin_creation_still_rejects_duplicate_email_addresses(self):
        response = self.client.post(self.add_url, self.add_data(
            email=self.reader.email.upper(),
        ))
        self.assertEqual(response.status_code, 200)
        self.assertIn("email", response.context["adminform"].form.errors)
        self.assertFalse(
            CustomUser.objects.filter(username="new_admin_reader").exists()
        )

    def test_change_page_has_a_readonly_password_and_password_change_link(self):
        response = self.client.get(self.change_url)
        self.assertEqual(response.status_code, 200)
        fields = response.context["adminform"].form.fields
        self.assertTrue(fields["password"].disabled)
        self.assertContains(response, 'href="../password/"')
        self.assertEqual(urljoin(self.change_url, "../password/"), self.password_url)
        self.assertNotContains(response, 'name="password"')
        self.assertTrue({
            "role", "groups", "subscribed_publishers", "subscribed_journalists",
        } <= fields.keys())

    def test_ordinary_edit_preserves_hash_subscriptions_and_editor_grant(self):
        editor_group, _ = Group.objects.get_or_create(name="Editor")
        self.reader.groups.add(editor_group)
        original_hash = self.reader.password
        response = self.client.post(self.change_url, self.change_data(
            password="A forged password field must be ignored",
        ))
        self.assertEqual(response.status_code, 302)
        self.reader.refresh_from_db()
        self.assertEqual(self.reader.first_name, "Updated in admin")
        self.assertEqual(self.reader.password, original_hash)
        self.assertTrue(self.reader.has_editor_access)
        self.assertEqual(self.reader.subscribed_publishers.get(), self.publisher)
        self.assertEqual(self.reader.subscribed_journalists.get(), self.journalist)
        self.assert_password_works(self.reader, self.password)

    def test_admin_role_change_preserves_hash_and_clears_reader_subscriptions(self):
        original_hash = self.reader.password
        response = self.client.post(
            self.change_url, self.change_data(role="journalist")
        )
        self.assertEqual(response.status_code, 302)
        self.reader.refresh_from_db()
        self.assertEqual(self.reader.role, "journalist")
        self.assertEqual(self.reader.groups.get().name, "Journalist")
        self.assertEqual(self.reader.password, original_hash)
        self.assertFalse(self.reader.subscribed_publishers.exists())
        self.assertFalse(self.reader.subscribed_journalists.exists())
        self.assert_password_works(self.reader, self.password)

    def test_dedicated_password_change_sets_a_working_hash_and_keeps_news_data(self):
        response = self.client.post(self.password_url, {
            "password1": self.replacement, "password2": self.replacement,
            "usable_password": "true",
        })
        self.assertRedirects(response, self.change_url)
        self.assert_password_works(self.reader, self.replacement)
        self.assertFalse(self.reader.check_password(self.password))
        self.assertEqual(self.reader.role, "reader")
        self.assertEqual(self.reader.groups.get().name, "Reader")
        self.assertEqual(self.reader.subscribed_publishers.get(), self.publisher)
        self.assertEqual(self.reader.subscribed_journalists.get(), self.journalist)

    def test_invalid_password_change_preserves_the_original_password(self):
        original_hash = self.reader.password
        for password1, password2 in ((self.replacement, "Different"), ("123", "123")):
            with self.subTest(password1=password1):
                response = self.client.post(self.password_url, {
                    "password1": password1, "password2": password2,
                    "usable_password": "true",
                })
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["adminForm"].form.errors)
                self.reader.refresh_from_db()
                self.assertEqual(self.reader.password, original_hash)

    def test_nonstaff_user_cannot_use_the_admin_password_change_route(self):
        self.client.force_login(self.reader)
        original_hash = self.reader.password
        response = self.client.post(self.password_url, {
            "password1": self.replacement, "password2": self.replacement,
            "usable_password": "true",
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.startswith(reverse("admin:login")))
        self.reader.refresh_from_db()
        self.assertEqual(self.reader.password, original_hash)
