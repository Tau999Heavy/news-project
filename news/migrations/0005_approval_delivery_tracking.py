"""Track approval events without changing historical approval records."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("news", "0004_article_editor_feedback"),
    ]

    operations = [
        migrations.AddField(
            model_name="article",
            name="approval_event_id",
            field=models.UUIDField(blank=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name="article",
            name="approval_email_sent_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.AddField(
            model_name="approvedarticlelog",
            name="approval_event_id",
            field=models.UUIDField(
                blank=True, editable=False, null=True, unique=True
            ),
        ),
    ]
