from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0003_cash_shift_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="expense",
            name="is_voided",
            field=models.BooleanField(default=False),
        ),
    ]