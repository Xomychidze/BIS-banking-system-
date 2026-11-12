from django.db import models

RATE_SCALE = 1_000_000  # rate_scaled / RATE_SCALE = курс from -> to


class FxRate(models.Model):
    """Курс from_currency -> to_currency. Целое число, float запрещён."""

    from_currency = models.CharField(max_length=3)
    to_currency = models.CharField(max_length=3)
    rate_scaled = models.BigIntegerField()  # 480.50 KZT за 1 USD -> 480_500_000
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "fx_rates"
        constraints = [
            models.UniqueConstraint(fields=["from_currency", "to_currency"], name="fx_rates_pair_uniq"),
            models.CheckConstraint(condition=models.Q(rate_scaled__gt=0), name="fx_rates_rate_positive"),
            models.CheckConstraint(
                condition=~models.Q(from_currency=models.F("to_currency")), name="fx_rates_distinct_ccy"
            ),
        ]
