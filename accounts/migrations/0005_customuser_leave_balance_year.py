from django.db import migrations, models

import accounts.models


def mark_current_year(apps, schema_editor):
    """Existing users keep their balance for this year. The first reset
    happens on 1 January of next year."""
    from django.utils import timezone

    CustomUser = apps.get_model("accounts", "CustomUser")
    CustomUser.objects.update(leave_balance_year=timezone.localdate().year)


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0004_remove_location_birthday_emergency"),
    ]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="leave_balance_year",
            field=models.PositiveIntegerField(default=accounts.models.current_year, editable=False),
        ),
        migrations.RunPython(mark_current_year, migrations.RunPython.noop),
    ]
