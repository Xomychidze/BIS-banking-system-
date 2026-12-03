"""Безопасный режим клиента: личный дневной лимит и доверенные получатели.
Настройки живут в lending (таблицы Алины); core читает их через реестр моделей, без импорта lending."""
from datetime import timedelta
from uuid import UUID

from django.apps import apps as django_apps
from django.db.models import Sum
from django.utils import timezone
from py_common.problem import ProblemError

from ..models import Account, Transfer, TransferStatus

UNTRUSTED_LARGE_MINOR = 50_000_00  # с включённым режимом перевод чужому не из списка доверенных выше 50 000 ₸ запрещён
BASE_CURRENCY = "KZT"


def spent_last_24h(actor_id: UUID) -> int:
    """Сколько клиент отправил за последние 24 часа (KZT, не считая переводов между своими счетами)."""
    since = timezone.now() - timedelta(hours=24)
    own = Account.objects.filter(owner_id=actor_id).values("id")
    total = (
        Transfer.objects.filter(from_account__owner_id=actor_id, currency=BASE_CURRENCY, created_at__gte=since,
                                status__in=[TransferStatus.COMPLETED, TransferStatus.FLAGGED])
        .exclude(to_account_id__in=own)
        .aggregate(s=Sum("amount_minor"))["s"]
    )
    return total or 0


def check_transfer(*, actor_id: UUID, to_account_id: UUID, amount_minor: int, currency: str) -> None:
    """Бросает ProblemError, если перевод нарушает безопасный режим клиента. Нет настроек: ничего не делает."""
    if currency != BASE_CURRENCY:
        return
    settings_model = django_apps.get_model("lending", "SafeModeSettings")
    cfg = settings_model.objects.filter(client_id=actor_id).first()
    if cfg is None or not cfg.enabled:
        return
    to_acc = Account.objects.filter(id=to_account_id).first()
    if to_acc is None or to_acc.owner_id == actor_id:
        return  # между своими счетами: не ограничиваем
    if cfg.daily_limit_minor is not None:
        spent = spent_last_24h(actor_id)
        if spent + amount_minor > cfg.daily_limit_minor:
            left = max(0, cfg.daily_limit_minor - spent)
            raise ProblemError("daily_limit_exceeded", "Превышен ваш дневной лимит", 422,
                               detail=f"Безопасный режим: осталось {left / 100:.2f} ₸ из лимита за 24 часа")
    if amount_minor > UNTRUSTED_LARGE_MINOR:
        trusted = django_apps.get_model("lending", "TrustedRecipient")
        if not trusted.objects.filter(client_id=actor_id, recipient_account_id=to_account_id).exists():
            raise ProblemError("recipient_not_trusted", "Получатель не в списке доверенных", 422,
                               detail="Безопасный режим: крупные переводы только доверенным получателям")
