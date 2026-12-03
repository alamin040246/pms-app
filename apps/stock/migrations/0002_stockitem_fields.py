from decimal import Decimal

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


STOCK_UNITS = {
    "pcs",
    "bottle",
    "pack",
    "set",
    "roll",
    "kg",
    "gram",
    "litre",
    "ml",
    "box",
    "pair",
    "dozen",
    "bundle",
}


def forwards_backfill(apps, schema_editor):
    StockItem = apps.get_model("stock", "StockItem")
    now = django.utils.timezone.now()
    for item in StockItem.objects.all():
        changed = []
        if item.unit not in STOCK_UNITS:
            item.unit = "pcs"
            changed.append("unit")
        if item.reorder_level is None:
            item.reorder_level = Decimal("0")
            changed.append("reorder_level")
        rule = item.usage_rule
        if rule and rule.get("qty", 0) > 0:
            item.checkin_qty = rule["qty"]
            per = rule.get("per", "room")
            when = rule.get("when", "stay")
            if per in ("room", "guest"):
                item.usage_per = per
            if when in ("stay", "night"):
                item.usage_frequency = when
            changed.extend(["checkin_qty", "usage_per", "usage_frequency"])
        if not getattr(item, "created_at", None):
            item.created_at = now
            changed.append("created_at")
        if not getattr(item, "updated_at", None):
            item.updated_at = now
            changed.append("updated_at")
        if changed:
            item.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ("stock", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="stockitem",
            name="checkin_qty",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=12, null=True
            ),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="extra_price",
            field=models.DecimalField(
                blank=True, decimal_places=2, max_digits=12, null=True
            ),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="usage_frequency",
            field=models.CharField(
                blank=True,
                choices=[("stay", "Per stay"), ("night", "Each night")],
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="usage_per",
            field=models.CharField(
                blank=True,
                choices=[("room", "Per room"), ("guest", "Per guest")],
                max_length=10,
            ),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="supplier",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="stock_items",
                to="stock.supplier",
            ),
        ),
        migrations.AddField(
            model_name="stockitem",
            name="created_at",
            field=models.DateTimeField(
                auto_now_add=True,
                default=django.utils.timezone.now,
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="stockitem",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AlterField(
            model_name="stockitem",
            name="reorder_level",
            field=models.DecimalField(
                decimal_places=2, default=0, max_digits=12
            ),
        ),
        migrations.AlterField(
            model_name="stockitem",
            name="unit",
            field=models.CharField(
                choices=[
                    ("pcs", "pcs"),
                    ("bottle", "bottle"),
                    ("pack", "pack"),
                    ("set", "set"),
                    ("roll", "roll"),
                    ("kg", "kg"),
                    ("gram", "gram"),
                    ("litre", "litre"),
                    ("ml", "ml"),
                    ("box", "box"),
                    ("pair", "pair"),
                    ("dozen", "dozen"),
                    ("bundle", "bundle"),
                ],
                default="pcs",
                max_length=20,
            ),
        ),
        migrations.RunPython(forwards_backfill, migrations.RunPython.noop),
    ]