"""Казино на демо-деньгах: игра «кости» (бросок ниже target). Деньги двигаются проводками через public API core.
Ответственная игра: лимит ставки, дневной лимит проигрыша (учитывает личный лимит безопасного режима), потолок выплаты."""
from datetime import timedelta
from uuid import UUID

from apps.core.services import public
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from py_common.audit import write_audit
from py_common.money import Money
from py_common.problem import ProblemError

from . import fair, slots
from .models import CasinoBet, CasinoSeed

CURRENCY = "KZT"
MIN_BET, MAX_BET = 100_00, 100_000_00
MAX_PAYOUT = 1_000_000_00
DAILY_LOSS_LIMIT = 200_000_00


def _err(field, message):
    return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": message}])


def active_seed(user_id: UUID, *, lock=False) -> CasinoSeed:
    qs = CasinoSeed.objects.filter(user_id=user_id, active=True)
    seed = (qs.select_for_update() if lock else qs).first()
    if seed is None:
        secret = fair.new_server_seed()
        try:
            with transaction.atomic():
                seed = CasinoSeed.objects.create(user_id=user_id, server_seed=secret, server_seed_hash=fair.seed_hash(secret),
                                                 client_seed=fair.new_server_seed()[:16])
        except Exception:  # noqa: BLE001  параллельно создали
            seed = qs.first()
            if seed is None:
                raise
        if lock:
            seed = CasinoSeed.objects.select_for_update().get(id=seed.id)
    return seed


def rotate_seed(user_id: UUID, client_seed: str | None) -> tuple[CasinoSeed, CasinoSeed | None]:
    """Заменить пару сидов; старый server_seed раскрывается (можно перепроверить все прошлые ставки)."""
    if client_seed is not None and (not isinstance(client_seed, str) or not 1 <= len(client_seed) <= 64
                                    or not client_seed.isprintable()):
        raise _err("client_seed", "строка 1-64 печатных символа")
    with transaction.atomic():
        old = CasinoSeed.objects.select_for_update().filter(user_id=user_id, active=True).first()
        if old is not None:
            old.active, old.revealed_at = False, timezone.now()
            old.save(update_fields=["active", "revealed_at"])
        secret = fair.new_server_seed()
        new = CasinoSeed.objects.create(user_id=user_id, server_seed=secret, server_seed_hash=fair.seed_hash(secret),
                                        client_seed=client_seed or fair.new_server_seed()[:16])
        write_audit(str(user_id), "casino.seed_rotate", ("casino_seed", str(new.id)), {"revealed": bool(old)})
    return new, old


def lost_last_24h(user_id: UUID) -> int:
    since = timezone.now() - timedelta(hours=24)
    net = CasinoBet.objects.filter(user_id=user_id, created_at__gte=since).aggregate(s=Sum("net_minor"))["s"] or 0
    return max(0, -net)


def loss_limit(user_id: UUID) -> int:
    from apps.lending.models import SafeModeSettings  # личный лимит безопасного режима только ужесточает

    cfg = SafeModeSettings.objects.filter(client_id=user_id).first()
    if cfg and cfg.enabled and cfg.daily_limit_minor:
        return min(DAILY_LOSS_LIMIT, cfg.daily_limit_minor)
    return DAILY_LOSS_LIMIT


def place_bet(*, user_id: UUID, account_id: UUID, amount_minor, target=None, game="dice") -> CasinoBet:
    if game not in ("dice", "slots"):
        raise _err("game", "доступны игры dice и slots")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or not MIN_BET <= amount_minor <= MAX_BET:
        raise _err("amount.amount_minor", "ставка от 100 до 100 000 ₸")
    if game == "slots":
        target = 0  # в слоте шанс не выбирается
        win_payout = amount_minor * slots.MAX_MULTIPLIER  # худший случай: джекпот
    else:
        if isinstance(target, bool) or not isinstance(target, int) or not 2 <= target <= 98:
            raise _err("target", "целое число от 2 до 98 (шанс выигрыша в процентах)")
        win_payout = fair.payout(amount_minor, target)
    if win_payout > MAX_PAYOUT:
        raise ProblemError("limit_exceeded", "Слишком большой возможный выигрыш", 422,
                           detail="Уменьшите ставку или выберите больший шанс")
    with transaction.atomic():
        account = public.get_customer_account(account_id, user_id)
        if account is None:
            raise ProblemError("account_not_found", "Счёт не найден", 404)
        if account.currency != CURRENCY:
            raise ProblemError("currency_mismatch", "Казино работает со счетами в KZT", 422)
        seed = active_seed(user_id, lock=True)
        limit = loss_limit(user_id)
        if lost_last_24h(user_id) + amount_minor > limit:
            raise ProblemError("casino_limit_exceeded", "Дневной лимит проигрыша исчерпан", 422,
                               detail=f"Ответственная игра: не больше {limit / 100:.0f} ₸ проигрыша за 24 часа")
        nonce = seed.nonce
        value = fair.roll(seed.server_seed, seed.client_seed, nonce)
        if game == "slots":
            payout = slots.payout(amount_minor, value)
            win = payout > amount_minor  # выигрыш только если больше ставки; ×1 это возврат
        else:
            win = fair.is_win(value, target)
            payout = win_payout if win else 0
        net = payout - amount_minor
        house = public.service_account_id("casino", CURRENCY)
        entry = public.post_entry(
            [public.Posting(account_id, Money(net, CURRENCY)), public.Posting(house, Money(-net, CURRENCY))],
            (f"Казино: слот, {'выигрыш' if win else 'проигрыш'}" if game == "slots"
             else f"Казино: кости, шанс {target}%, {'выигрыш' if win else 'проигрыш'}"), f"casino-{seed.id}-{nonce}",
        )
        seed.nonce = nonce + 1
        seed.save(update_fields=["nonce"])
        bet = CasinoBet.objects.create(user_id=user_id, account_id=account_id, seed=seed, nonce=nonce, game=game,
                                       amount_minor=amount_minor, target=target, roll=value, win=win,
                                       payout_minor=payout, net_minor=net, entry_id=entry.id)
        write_audit(str(user_id), "casino.bet", ("casino_bet", str(bet.id)),
                    {"game": game, "amount_minor": amount_minor, "target": target, "win": win, "net_minor": net})
    return bet
