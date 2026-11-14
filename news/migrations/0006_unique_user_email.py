"""Enforce case-insensitive email uniqueness while preserving optional emails."""

from django.db import migrations, models
from django.db.models.functions import Collate, Lower, NullIf, Trim


MESSAGE = "This email address is already registered."


def check_email_conflicts(apps, schema_editor):
    """Stop before schema changes when existing addresses would conflict."""
    users = apps.get_model("news", "CustomUser").objects.using(
        schema_editor.connection.alias
    )
    conflicts = users.annotate(email_key=Collate(
        Lower(Trim("email")), "utf8mb4_unicode_ci"
    )).exclude(email_key="").exclude(email_key__isnull=True).values(
        "email_key"
    ).annotate(total=models.Count("pk")).filter(total__gt=1)
    if conflicts.exists():
        raise RuntimeError(
            "Duplicate email addresses prevent migration 0006_unique_user_email. "
            "Resolve the conflicting addresses and retry; no accounts were deleted."
        )


def normalize_existing_emails(apps, schema_editor):
    """Trim addresses and use NULL for missing emails before adding uniqueness."""
    users = apps.get_model("news", "CustomUser").objects.using(
        schema_editor.connection.alias
    )
    users.update(email=NullIf(Trim("email"), models.Value("")))


def restore_blank_emails(apps, schema_editor):
    """Restore the previous representation when reversing this migration."""
    users = apps.get_model("news", "CustomUser").objects.using(
        schema_editor.connection.alias
    )
    users.filter(email__isnull=True).update(email="")


class Migration(migrations.Migration):
    dependencies = [("news", "0005_approval_delivery_tracking")]

    operations = [
        migrations.RunPython(check_email_conflicts, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="customuser", name="email",
            field=models.EmailField(
                "email address", max_length=254, blank=True, null=True,
                default=None, error_messages={"unique": MESSAGE},
            ),
        ),
        migrations.RunPython(normalize_existing_emails, restore_blank_emails),
        # Set collation after nullability changes: MySQL's MODIFY for NULL
        # otherwise resets it to the table default in a separate statement.
        migrations.AlterField(
            model_name="customuser", name="email",
            field=models.EmailField(
                "email address", max_length=254, blank=True, null=True,
                default=None, unique=True, db_collation="utf8mb4_unicode_ci",
                error_messages={"unique": MESSAGE},
            ),
        ),
    ]
