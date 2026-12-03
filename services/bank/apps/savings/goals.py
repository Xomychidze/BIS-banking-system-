"""Цели и копилки. Деньги лежат на служебном счёте «Копилки» (SAVINGS), его баланс равен сумме saved_minor
активных целей (по этому равенству работает сверка). Достигнутая цель сразу возвращает деньги клиенту."""
from uuid import UUID

from apps.common.clock import bank_now
from apps.core.services import public
from django.db import transaction
from py_common.audit import write_audit
from py_common.money import Money
from py_common.problem import ProblemError

from .models import MAX_ACTIVE_GOALS, Goal, GoalStatus

CURRENCY = "KZT"
MIN_TARGET, MAX_TARGET = 1_000_00, 100_000_000_00


def _err(field, message):
    return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": message}])


def create_goal(*, client_id: UUID, title, target_minor, target_date) -> Goal:
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        raise _err("title", "строка 1-100 символов")
    if isinstance(target_minor, bool) or not isinstance(target_minor, int) or not MIN_TARGET <= target_minor <= MAX_TARGET:
        raise _err("target.amount_minor", "цель от 1 000 до 100 000 000 ₸")
    if target_date <= bank_now().date():
        raise _err("target_date", "дата цели должна быть в будущем")
    try:
        with transaction.atomic():
            goal = Goal.objects.create(client_id=client_id, title=title.strip(), target_minor=target_minor,
                                       target_date=target_date)
            write_audit(str(client_id), "goal.create", ("goal", str(goal.id)), {"target_minor": target_minor})
    except Exception as exc:  # noqa: BLE001
        if "goals_limit" in str(exc):
            raise ProblemError("limit_exceeded", f"Не больше {MAX_ACTIVE_GOALS} активных целей", 422) from None
        raise
    return goal


def _locked_goal(client_id: UUID, goal_id: UUID) -> Goal:
    goal = Goal.objects.select_for_update().filter(id=goal_id, client_id=client_id).first()
    if goal is None:
        raise ProblemError("not_found", "Цель не найдена", 404)
    return goal


def _account(client_id: UUID, account_id: UUID):
    acc = public.get_customer_account(account_id, client_id)
    if acc is None:
        raise ProblemError("account_not_found", "Счёт не найден", 404)
    if acc.currency != CURRENCY:
        raise ProblemError("currency_mismatch", "Копилки работают со счетами в KZT", 422)
    return acc


def deposit(*, client_id: UUID, goal_id: UUID, account_id: UUID, amount_minor: int) -> Goal:
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
        raise _err("amount.amount_minor", "положительное целое число")
    with transaction.atomic():
        goal = _locked_goal(client_id, goal_id)
        if goal.status != GoalStatus.ACTIVE:
            raise ProblemError("conflict", "Цель уже закрыта", 409)
        acc = _account(client_id, account_id)
        if goal.saved_minor + amount_minor > goal.target_minor:
            raise ProblemError("limit_exceeded", "Сумма больше, чем нужно до цели", 422,
                               detail=f"До цели осталось {(goal.target_minor - goal.saved_minor) / 100:.2f} ₸")
        savings = public.service_account_id("savings", CURRENCY)
        public.post_entry([public.Posting(acc.id, Money(-amount_minor, CURRENCY)),
                           public.Posting(savings, Money(amount_minor, CURRENCY))],
                          f"Копилка «{goal.title}»", f"goal-dep-{goal.id}-{goal.saved_minor}-{amount_minor}")
        goal.saved_minor += amount_minor
        reached = goal.saved_minor == goal.target_minor
        if reached:  # цель достигнута: деньги возвращаются на счёт, сверка считает только активные цели
            public.post_entry([public.Posting(savings, Money(-goal.saved_minor, CURRENCY)),
                               public.Posting(acc.id, Money(goal.saved_minor, CURRENCY))],
                              f"Цель «{goal.title}» достигнута", f"goal-done-{goal.id}")
            goal.status = GoalStatus.DONE
        goal.save(update_fields=["saved_minor", "status"])
        write_audit(str(client_id), "goal.deposit", ("goal", str(goal.id)),
                    {"amount_minor": amount_minor, "reached": reached})
    return goal


def withdraw(*, client_id: UUID, goal_id: UUID, account_id: UUID, amount_minor: int) -> Goal:
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
        raise _err("amount.amount_minor", "положительное целое число")
    with transaction.atomic():
        goal = _locked_goal(client_id, goal_id)
        if goal.status != GoalStatus.ACTIVE:
            raise ProblemError("conflict", "Цель уже закрыта", 409)
        acc = _account(client_id, account_id)
        if amount_minor > goal.saved_minor:
            raise ProblemError("insufficient_funds", "В копилке нет столько", 422,
                               detail=f"Накоплено {goal.saved_minor / 100:.2f} ₸")
        savings = public.service_account_id("savings", CURRENCY)
        public.post_entry([public.Posting(savings, Money(-amount_minor, CURRENCY)),
                           public.Posting(acc.id, Money(amount_minor, CURRENCY))],
                          f"Вывод из копилки «{goal.title}»", f"goal-wd-{goal.id}-{goal.saved_minor}-{amount_minor}")
        goal.saved_minor -= amount_minor
        goal.save(update_fields=["saved_minor"])
        write_audit(str(client_id), "goal.withdraw", ("goal", str(goal.id)), {"amount_minor": amount_minor})
    return goal


def months_left(goal: Goal) -> int:
    days = (goal.target_date - bank_now().date()).days
    return max(1, -(-days // 30))


def monthly_needed(goal: Goal) -> int:
    """Сколько откладывать в месяц, чтобы успеть к дате цели (по банковскому времени)."""
    if goal.status != GoalStatus.ACTIVE:
        return 0
    return -(-(goal.target_minor - goal.saved_minor) // months_left(goal))
