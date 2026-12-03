from django.db import models
from django.db.models import F, Q


class ChainBlock(models.Model):
    """Запечатанный блок журнала. Append-only: UPDATE/DELETE/TRUNCATE запрещены триггером,
    ссылку на предыдущий блок и рост диапазона проверяет триггер БД (см. миграцию 0002)."""

    height = models.BigIntegerField(primary_key=True)
    prev_hash = models.CharField(max_length=64)
    merkle_root = models.CharField(max_length=64)
    block_hash = models.CharField(max_length=64, unique=True)
    first_posting_id = models.BigIntegerField()
    last_posting_id = models.BigIntegerField()
    postings_count = models.IntegerField()
    sealed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "chain_blocks"
        constraints = [
            models.CheckConstraint(condition=Q(height__gte=1), name="chain_height_positive"),
            models.CheckConstraint(condition=Q(last_posting_id__gte=F("first_posting_id")), name="chain_range_valid"),
            models.CheckConstraint(condition=Q(postings_count__gte=1), name="chain_count_positive"),
        ]
