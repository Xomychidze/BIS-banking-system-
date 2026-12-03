"""Слот не выбирает шанс: target = 0. Для костей прежнее правило 2..98 проверяет код."""
from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("casino", "0002_casino_sql")]
    operations = [
        migrations.RemoveConstraint(model_name="casinobet", name="casino_target_range"),
        migrations.AddConstraint(model_name="casinobet", constraint=models.CheckConstraint(
            condition=Q(target__gte=0, target__lte=98), name="casino_target_range")),
    ]
