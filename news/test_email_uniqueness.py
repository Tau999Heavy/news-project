"""Email uniqueness, concurrent registration, and migration regression tests."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from django import forms
from django.contrib.messages import get_messages
from django.db import IntegrityError, close_old_connections, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.migrations.recorder import MigrationRecorder
from django.test import Client, TestCase, TransactionTestCase
from django.urls import reverse

from .forms import CustomUserAdminForm, RegisterForm
from .models import CustomUser, DUPLICATE_EMAIL_MESSAGE
from .views import RegisterView


class EmailUniquenessTests(TestCase):
    """A unique database index protects every account write, not just forms."""

    def setUp(self):
        self.existing = CustomUser.objects.create_user(
            username="email_existing", email="existing@example.com", role="reader"
        )
        self.data = {
            "username": "email_new", "email": "new@example.com", "role": "reader",
            "password1": "New-account-password-42!",
            "password2": "New-account-password-42!",
        }

    def test_database_rejects_duplicate_emails_regardless_of_case(self):
        for email in ("existing@example.com", "EXISTING@EXAMPLE.COM"):
            with self.subTest(email=email):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    CustomUser.objects.create_user(
                        username="email_duplicate", email=email, role="journalist"
                    )
                self.assertFalse(
                    CustomUser.objects.filter(username="email_duplicate").exists()
                )
        self.assertEqual(CustomUser.objects.count(), 1)

    def test_duplicate_email_updates_are_blocked_without_changing_saved_account(self):
        other = CustomUser.objects.create_user(
            username="email_other", email="other@example.com", role="reader"
        )
        other.email = "EXISTING@example.com"
        with self.assertRaises(IntegrityError), transaction.atomic():
            other.save(update_fields=["email"])
        other.refresh_from_db()
        self.assertEqual(other.email, "other@example.com")
        self.assertEqual(self.existing.email, "existing@example.com")

    def test_multiple_administrative_accounts_can_have_no_email(self):
        for index, email in enumerate((None, "", "   ")):
            user = CustomUser.objects.create_user(
                username=f"email_blank_{index}", email=email, role="reader"
            )
            user.refresh_from_db()
            self.assertIsNone(user.email)
        self.assertEqual(CustomUser.objects.filter(email__isnull=True).count(), 3)
        form = RegisterForm({**self.data, "email": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("email", form.errors)

    def test_saving_email_trims_whitespace_before_database_validation(self):
        user = CustomUser.objects.create_user(
            username="email_trimmed", email="  trimmed@example.com  ", role="reader"
        )
        self.assertEqual(user.email, "trimmed@example.com")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create_user(
                username="email_trimmed_duplicate",
                email=" TRIMMED@example.com ", role="reader",
            )

    def test_bulk_writes_cannot_bypass_database_uniqueness(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.bulk_create([
                CustomUser(
                    username="email_bulk", email="EXISTING@example.com", role="reader"
                ),
            ])
        self.assertFalse(CustomUser.objects.filter(username="email_bulk").exists())

    def test_two_prevalidated_forms_cannot_save_the_same_email(self):
        first = RegisterForm(self.data)
        second = RegisterForm({**self.data, "username": "email_second"})
        self.assertTrue(first.is_valid(), first.errors)
        self.assertTrue(second.is_valid(), second.errors)
        first.save()
        with self.assertRaises(IntegrityError), transaction.atomic():
            second.save()
        self.assertEqual(
            CustomUser.objects.filter(email__iexact=self.data["email"]).count(), 1
        )
        self.assertFalse(CustomUser.objects.filter(username="email_second").exists())

    def test_registration_race_shows_warning_and_preserves_submitted_fields(self):
        original_validation = RegisterForm.is_valid

        def competing_registration(form):
            valid = original_validation(form)
            if valid:
                CustomUser.objects.create_user(
                    username="email_winner", email=form.cleaned_data["email"],
                    role="reader",
                )
            return valid

        with patch.object(RegisterForm, "is_valid", competing_registration):
            response = self.client.post(reverse("register"), self.data)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="message-warning"')
        self.assertContains(response, 'data-duplicate="true"')
        self.assertContains(response, DUPLICATE_EMAIL_MESSAGE, count=1)
        self.assertNotContains(response, "<li>" + DUPLICATE_EMAIL_MESSAGE + "</li>")
        form = response.context["form"]
        self.assertEqual(form.errors.as_data()["email"][0].code, "duplicate_email")
        self.assertEqual(form["username"].value(), self.data["username"])
        self.assertEqual(form["email"].value(), self.data["email"])
        self.assertFalse(CustomUser.objects.filter(username="email_new").exists())
        self.assertTrue(CustomUser.objects.filter(username="email_winner").exists())
        self.assertFalse(list(get_messages(response.wsgi_request)))

    def test_unrelated_integrity_errors_are_not_misreported_as_duplicate_emails(self):
        with patch.object(
            RegisterForm, "save", side_effect=IntegrityError("Other failure")
        ):
            with self.assertRaises(IntegrityError):
                self.client.post(reverse("register"), self.data)
        self.assertFalse(CustomUser.objects.filter(username="email_new").exists())

    def test_admin_rejects_another_accounts_email_but_accepts_own_email(self):
        form_type = forms.modelform_factory(
            CustomUser, form=CustomUserAdminForm,
            fields=("username", "role", "email",
                    "subscribed_publishers", "subscribed_journalists"),
        )
        other = CustomUser.objects.create_user(
            username="email_admin_other", email="admin-other@example.com", role="reader"
        )
        invalid = form_type({
            "username": other.username, "role": "reader",
            "email": "EXISTING@example.com",
        }, instance=other)
        self.assertFalse(invalid.is_valid())
        self.assertIn("email", invalid.errors)
        own = form_type({
            "username": self.existing.username, "role": "reader",
            "email": "EXISTING@example.com",
        }, instance=self.existing)
        self.assertTrue(own.is_valid(), own.errors)
        own.save()
        self.assertEqual(CustomUser.objects.count(), 2)


class ConcurrentEmailRegistrationTests(TransactionTestCase):
    """Exercise two real concurrent registration requests on separate connections."""

    def test_simultaneous_requests_create_one_account_and_one_warning(self):
        barrier = Barrier(2)
        original_save = RegisterView.form_valid

        def synchronized_save(view, form):
            barrier.wait(timeout=15)
            return original_save(view, form)

        def register(index):
            close_old_connections()
            try:
                response = Client().post(reverse("register"), {
                    "username": f"email_concurrent_{index}",
                    "email": (
                        "CONCURRENT@example.com" if index else "concurrent@example.com"
                    ),
                    "role": "reader", "password1": "Concurrent-account-pass-42!",
                    "password2": "Concurrent-account-pass-42!",
                })
                return response.status_code, response.content.decode()
            finally:
                close_old_connections()

        with patch.object(RegisterView, "form_valid", synchronized_save):
            with ThreadPoolExecutor(max_workers=2) as executor:
                results = list(executor.map(register, range(2)))
        self.assertEqual(sorted(status for status, _ in results), [200, 302])
        self.assertEqual(sum(DUPLICATE_EMAIL_MESSAGE in body for _, body in results), 1)
        winner = CustomUser.objects.get(email__iexact="concurrent@example.com")
        self.assertEqual(winner.groups.get().name, "Reader")
        self.assertEqual(CustomUser.objects.count(), 1)


class EmailMigrationTests(TransactionTestCase):
    """Verify legacy email normalization and safe refusal of conflicting data."""

    old_target = [("news", "0005_approval_delivery_tracking")]
    new_target = [("news", "0006_unique_user_email")]

    def setUp(self):
        super().setUp()
        executor = MigrationExecutor(connection)
        executor.migrate(self.old_target)
        self.old_users = executor.loader.project_state(self.old_target).apps.get_model(
            "news", "CustomUser"
        )

    def tearDown(self):
        try:
            self.old_users.objects.filter(
                username__startswith="email_migration_"
            ).delete()
            MigrationExecutor(connection).migrate(self.new_target)
        finally:
            super().tearDown()

    def test_migration_preserves_accounts_and_normalizes_optional_addresses(self):
        first = self.old_users.objects.create(
            username="email_migration_blank", role="reader", email=""
        )
        second = self.old_users.objects.create(
            username="email_migration_spaces", role="editor", email="   "
        )
        third = self.old_users.objects.create(
            username="email_migration_address", role="journalist",
            email=" Existing@Example.com ", first_name="Preserved",
        )
        MigrationExecutor(connection).migrate(self.new_target)
        self.assertIsNone(CustomUser.objects.get(pk=first.pk).email)
        self.assertIsNone(CustomUser.objects.get(pk=second.pk).email)
        migrated = CustomUser.objects.get(pk=third.pk)
        self.assertEqual(migrated.email, "Existing@Example.com")
        self.assertEqual(migrated.first_name, "Preserved")
        self.assertEqual(migrated.role, "journalist")
        self.assertEqual(CustomUser.objects.count(), 3)
        with connection.cursor() as cursor:
            cursor.execute("SHOW FULL COLUMNS FROM news_customuser LIKE %s", ["email"])
            column = cursor.fetchone()
        self.assertEqual(column[2], "utf8mb4_unicode_ci")
        self.assertEqual(column[3], "YES")
        with self.assertRaises(IntegrityError), transaction.atomic():
            CustomUser.objects.create_user(
                username="email_migration_duplicate", role="reader",
                email="existing@example.com",
            )

    def test_migration_stops_before_changes_when_existing_emails_conflict(self):
        emails = ("duplicate@example.com", " DUPLICATE@example.com ")
        for index, email in enumerate(emails):
            self.old_users.objects.create(
                username=f"email_migration_conflict_{index}", email=email, role="reader"
            )
        before = list(self.old_users.objects.order_by("pk").values())
        with self.assertRaisesMessage(RuntimeError, "Duplicate email addresses"):
            MigrationExecutor(connection).migrate(self.new_target)
        self.assertEqual(before, list(self.old_users.objects.order_by("pk").values()))
        self.assertNotIn(
            ("news", "0006_unique_user_email"),
            MigrationRecorder(connection).applied_migrations(),
        )
