"""bank_integrity_report: служебные счета (kind='system', например кассовый) законно уходят в минус,
поэтому проверка hold_not_above_balance относится только к клиентским счетам."""
import importlib

from django.db import migrations

_prev = importlib.import_module("apps.lending.migrations.0007_integrity_report")
FORWARD = _prev.FORWARD.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION").replace(
    "FROM accounts a WHERE a.hold_minor > a.balance_minor",
    "FROM accounts a WHERE a.kind <> 'system' AND a.hold_minor > a.balance_minor",
)
assert FORWARD != _prev.FORWARD and "kind <> 'system'" in FORWARD


class Migration(migrations.Migration):
    dependencies = [("lending", "0007_integrity_report")]
    operations = [migrations.RunSQL(FORWARD, _prev.FORWARD.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION"))]
