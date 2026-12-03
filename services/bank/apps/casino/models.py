import uuid

from django.db import models
from django.db.models import Q


class CasinoSeed(models.Model):
    """Пара сидов честной игры. server_seed скрыт, пока сид не заменён; клиент видит только его sha256 заранее."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)
    server_seed = models.CharField(max_length=64)  # 32 случайных байта, hex
    server_seed_hash = models.CharField(max_length=64)
    client_seed = models.CharField(max_length=64)
    nonce = models.IntegerField(default=0)  # номер следующей ставки на этой паре
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revealed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "casino_seeds"
        constraints = [
            models.UniqueConstraint(fields=["user_id"], condition=Q(active=True), name="casino_one_active_seed"),
            models.CheckConstraint(condition=Q(nonce__gte=0), name="casino_nonce_nonneg"),
        ]


class CasinoBet(models.Model):
    """Ставка. Неизменяема (триггер): исход можно перепроверить по сидам."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)
    account_id = models.UUIDField()
    seed = models.ForeignKey(CasinoSeed, on_delete=models.PROTECT, related_name="bets")
    nonce = models.IntegerField()
    game = models.CharField(max_length=8, default="dice")
    amount_minor = models.BigIntegerField()
    target = models.IntegerField()  # выигрыш, если бросок меньше target (2..98 процентов)
    roll = models.IntegerField()  # 0..9999 (сотые доли процента): 4217 это 42.17
    win = models.BooleanField()
    payout_minor = models.BigIntegerField()  # сколько вернули с учётом ставки (0 при проигрыше)
    net_minor = models.BigIntegerField()  # изменение баланса клиента: payout - amount
    entry_id = models.UUIDField()  # проводка ledger
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "casino_bets"
        constraints = [
            models.CheckConstraint(condition=Q(amount_minor__gt=0), name="casino_amount_positive"),
            models.CheckConstraint(condition=Q(target__gte=2, target__lte=98), name="casino_target_range"),
            models.CheckConstraint(condition=Q(roll__gte=0, roll__lte=9999), name="casino_roll_range"),
            models.UniqueConstraint(fields=["seed", "nonce"], name="casino_seed_nonce_uniq"),
            models.CheckConstraint(condition=Q(net_minor=models.F("payout_minor") - models.F("amount_minor")), name="casino_net_consistent"),
        ]
