from django.db import migrations, models

# Демо-курсы (нет реальных денег). Курс X -> KZT и обратный KZT -> X, scale 1_000_000.
SEED = [
    ("USD", "KZT", 480_500_000),
    ("KZT", "USD", 2_081),
    ("EUR", "KZT", 520_000_000),
    ("KZT", "EUR", 1_923),
]


def seed(apps, schema_editor):
    FxRate = apps.get_model("fx", "FxRate")
    for f, t, r in SEED:
        FxRate.objects.update_or_create(from_currency=f, to_currency=t, defaults={"rate_scaled": r})


class Migration(migrations.Migration):
    initial = True
    dependencies = []

    operations = [
        migrations.CreateModel(
            name="FxRate",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("from_currency", models.CharField(max_length=3)),
                ("to_currency", models.CharField(max_length=3)),
                ("rate_scaled", models.BigIntegerField()),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"db_table": "fx_rates"},
        ),
        migrations.AddConstraint(
            model_name="fxrate",
            constraint=models.UniqueConstraint(fields=("from_currency", "to_currency"), name="fx_rates_pair_uniq"),
        ),
        migrations.AddConstraint(
            model_name="fxrate",
            constraint=models.CheckConstraint(condition=models.Q(rate_scaled__gt=0), name="fx_rates_rate_positive"),
        ),
        migrations.AddConstraint(
            model_name="fxrate",
            constraint=models.CheckConstraint(
                condition=~models.Q(from_currency=models.F("to_currency")), name="fx_rates_distinct_ccy"
            ),
        ),
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
