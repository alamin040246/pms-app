from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("stock", "0002_stockitem_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="purchase",
            name="bill_no",
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name="purchase",
            name="bill_attachment",
            field=models.FileField(blank=True, upload_to="purchases/%Y/%m/"),
        ),
    ]