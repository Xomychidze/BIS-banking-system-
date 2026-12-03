"""HTTP-слой core: счета, пополнение, переводы, карты. Контракт: openapi.yaml.

Правила: объекты ищем сразу с фильтром по владельцу (чужое = 404, не 403);
денежные POST требуют Idempotency-Key; деньги только целыми minor units.
"""
import base64
import re
import uuid
from datetime import UTC, datetime

from django.db import transaction
from py_common.audit import write_audit
from py_common.idempotency import idempotent
from py_common.money import CURRENCY_EXPONENT
from py_common.problem import ProblemError, problem_response
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common import ratelimit
from apps.fraud.decision import explain as fraud_explain

from .models import (
    Account,
    AccountKind,
    AccountStatus,
    Card,
    CardStatus,
    IdempotencyRecord,
    Posting,
    Transfer,
)
from .services import cards as card_tools
from .services import identity_client, ledger, safemode
from .services.identity_client import require_kyc

STAFF = ("operator", "admin")
_NAME = re.compile(r"^[A-Za-z][A-Za-z .'-]{1,25}$")


# ---------- разбор входных данных ----------
def _validation(field, message):
    return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": message}])


def _body(request) -> dict:
    data = request.data
    if not isinstance(data, dict):
        raise _validation("body", "ожидается JSON-объект")
    return data


def _uuid(value, field) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError):
        raise _validation(field, "ожидается uuid") from None


def _money(value, field="amount") -> tuple[int, str]:
    if not isinstance(value, dict):
        raise _validation(field, "ожидается объект {amount_minor, currency}")
    amount, currency = value.get("amount_minor"), value.get("currency")
    if isinstance(amount, bool) or not isinstance(amount, int):
        raise _validation(f"{field}.amount_minor", "ожидается целое число (minor units)")
    if not isinstance(currency, str) or currency not in CURRENCY_EXPONENT:
        raise _validation(f"{field}.currency", "неизвестная валюта")
    return amount, currency


def _iso(moment) -> str:
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _user_id(request) -> uuid.UUID:
    return uuid.UUID(str(request.user.id))


# ---------- представления данных ----------
def account_out(a: Account) -> dict:
    return {
        "id": str(a.id),
        "number": a.number,
        "currency": a.currency,
        "balance": {"amount_minor": a.balance_minor, "currency": a.currency},
        "hold": {"amount_minor": a.hold_minor, "currency": a.currency},
        "status": a.status,
        "created_at": _iso(a.created_at),
    }


def transfer_out(t: Transfer) -> dict:
    return {
        "id": str(t.id),
        "from_account_id": str(t.from_account_id),
        "to_account_id": str(t.to_account_id),
        "amount": {"amount_minor": t.amount_minor, "currency": t.currency},
        "status": t.status,
        "comment": t.comment,
        "created_at": _iso(t.created_at),
    }


def flagged_out(case) -> dict:
    """Ответ клиенту про задержанный перевод: деньги не списаны, ждут проверки."""
    return {
        "id": str(case.id),
        "from_account_id": str(case.from_account_id),
        "to_account_id": str(case.to_account_id),
        "amount": {"amount_minor": case.amount_minor, "currency": case.currency},
        "status": "flagged",
        "comment": case.comment,
        "created_at": _iso(case.created_at),
        "reasons": [{"code": c, "message": fraud_explain(c)} for c in case.reasons],
    }


def card_out(c: Card, secrets_once: dict | None = None) -> dict:
    out = {
        "id": str(c.id),
        "account_id": str(c.account_id),
        "brand": c.brand,
        "last4": c.last4,
        "masked_number": f"•••• •••• •••• {c.last4}",
        "expiry": f"{c.expiry_month:02d}/{c.expiry_year % 100:02d}",
        "holder_name": c.holder_name,
        "status": c.status,
        "created_at": _iso(c.created_at),
    }
    if secrets_once:
        out.update(secrets_once)  # pan и cvv: только в ответе на выпуск, нигде не хранятся
    return out


def _own_account(request, account_id) -> Account:
    account = Account.objects.filter(id=account_id, owner_id=_user_id(request), kind=AccountKind.CUSTOMER).first()
    if account is None:
        raise ProblemError("account_not_found", "Счёт не найден", 404)
    return account


# ---------- счета ----------
class AccountListCreateView(APIView):
    def get(self, request):
        accounts = Account.objects.filter(owner_id=_user_id(request), kind=AccountKind.CUSTOMER).exclude(
            status=AccountStatus.CLOSED
        ).order_by("created_at", "id")
        return Response({"items": [account_out(a) for a in accounts]})

    def post(self, request):
        currency = _body(request).get("currency")
        if not isinstance(currency, str) or currency not in CURRENCY_EXPONENT:
            raise _validation("currency", "неизвестная валюта")
        require_kyc(request.user.id)
        return Response(account_out(ledger.open_account(_user_id(request), currency)), status=201)


class AccountDetailView(APIView):
    def get(self, request, account_id):
        return Response(account_out(_own_account(request, account_id)))


class StatementView(APIView):
    def get(self, request, account_id):
        account = _own_account(request, account_id)
        try:
            limit = int(request.query_params.get("limit", 20))
        except ValueError:
            raise _validation("limit", "ожидается целое") from None
        if not 1 <= limit <= 100:
            raise _validation("limit", "от 1 до 100")
        qs = Posting.objects.filter(account=account).select_related("entry").order_by("-id")
        cursor = request.query_params.get("cursor")
        if cursor:
            try:
                qs = qs.filter(id__lt=int(base64.urlsafe_b64decode(cursor.encode()).decode()))
            except (ValueError, UnicodeDecodeError):
                raise _validation("cursor", "некорректный курсор") from None
        rows = list(qs[: limit + 1])
        page, has_more = rows[:limit], len(rows) > limit
        items = []
        for p in page:
            kind = "topup" if p.entry.kind == "topup" else ("transfer_in" if p.amount_minor > 0 else "transfer_out")
            items.append({
                "id": str(p.id),
                "created_at": _iso(p.created_at),
                "kind": kind,
                "amount": {"amount_minor": abs(p.amount_minor), "currency": p.currency},
                "balance_after": {"amount_minor": p.balance_after_minor, "currency": p.currency},
                "description": p.entry.description,
            })
        next_cursor = base64.urlsafe_b64encode(str(page[-1].id).encode()).decode() if has_more else None
        return Response({"items": items, "next_cursor": next_cursor})


class TopupView(APIView):
    """Демо-пополнение (в продукте это был бы взнос наличными или входящий платёж).
    Клиент пополняет свой счёт, сотрудник любой."""

    @idempotent(IdempotencyRecord)
    def post(self, request, account_id):
        amount, currency = _money(_body(request).get("amount"))
        staff = getattr(request.user, "role", None) in STAFF
        if not staff:
            require_kyc(request.user.id)
        ledger.topup(actor_id=_user_id(request), account_id=account_id, amount_minor=amount, currency=currency,
                     allow_foreign=staff)
        account = Account.objects.get(id=account_id)
        return Response(account_out(account), status=201)


# ---------- переводы ----------
def _mask_email(email: str) -> str:
    name, _, domain = email.partition("@")
    return f"{name[:1]}***@{domain}"


def _resolve_email(request, raw, currency) -> tuple[uuid.UUID, str]:
    """Получатель по email -> его основной счёт в этой валюте. Любая неудача выглядит одинаково (не раскрываем,
    кто зарегистрирован): нет такого клиента, он не прошёл KYC, у него нет счёта в этой валюте."""
    if not isinstance(raw, str) or not re.fullmatch(r"[^@\s]{1,64}@[^@\s]{1,255}", raw.strip()) or len(raw) > 254:
        raise _validation("to_email", "ожидается email")
    email = raw.strip().lower()
    user = identity_client.find_user_by_email(email)
    not_found = ProblemError("not_found", "Получатель не найден", 404, detail="Получатель не найден или не может принять перевод")
    if user is None or user.get("kyc_status") != "approved" or not user.get("is_active"):
        raise not_found
    owner = uuid.UUID(user["user_id"])
    if owner == _user_id(request):
        raise _validation("to_email", "это ваш email: для переводов себе выберите «Между счетами»")
    acc = Account.objects.filter(owner_id=owner, kind=AccountKind.CUSTOMER, currency=currency,
                                 status=AccountStatus.ACTIVE).order_by("created_at").first()
    if acc is None:
        raise not_found
    return acc.id, f"Перевод по email {_mask_email(email)}"

class TransferCreateView(APIView):
    def post(self, request):
        # лимит снаружи идемпотентности: 429 не запоминается за ключом, повтор позже пройдёт
        ratelimit.check(f"transfer:{request.user.id}", ratelimit.transfers_limit())
        return self._create(request)

    @idempotent(IdempotencyRecord)
    def _create(self, request):
        body = _body(request)
        from_id = _uuid(body.get("from_account_id"), "from_account_id")
        amount, currency = _money(body.get("amount"))
        comment = body.get("comment", "")
        if not isinstance(comment, str) or len(comment) > 140:
            raise _validation("comment", "строка до 140 символов")
        to_id_raw, card_number, to_email = body.get("to_account_id"), body.get("to_card_number"), body.get("to_email")
        if sum(bool(x) for x in (to_id_raw, card_number, to_email)) != 1:
            raise _validation("to_account_id", "укажите ровно одно: to_account_id, to_card_number или to_email")
        require_kyc(request.user.id)

        to_description = ""
        if to_email:
            to_id, to_description = _resolve_email(request, to_email, currency)
        elif card_number:
            number = re.sub(r"[ -]", "", str(card_number))
            card = None
            if card_tools.luhn_valid(number):
                card = Card.objects.filter(pan_hash=card_tools.pan_hash(number), status=CardStatus.ACTIVE).first()
            if card is None:  # неверный номер и неизвестная карта выглядят одинаково
                raise ProblemError("card_not_found", "Карта не найдена", 404)
            to_id, to_description = card.account_id, f"Перевод на карту •••• {card.last4}"
        else:
            to_id = _uuid(to_id_raw, "to_account_id")

        safemode.check_transfer(actor_id=_user_id(request), to_account_id=to_id, amount_minor=amount, currency=currency)
        outcome, result = ledger.submit_transfer(actor_id=_user_id(request), from_id=from_id, to_id=to_id,
                                                 amount_minor=amount, currency=currency, comment=comment,
                                                 to_description=to_description)
        if outcome == "completed":
            return Response(transfer_out(result), status=201)
        if outcome == "flagged":
            return Response(flagged_out(result), status=202)
        # deny: возвращаем (а не бросаем) ответ, чтобы случай и аудит сохранились вместе с ним
        return problem_response(request, 422, "fraud_denied", "Перевод отклонён",
                                detail="Перевод отклонён системой безопасности")


class TransferDetailView(APIView):
    def get(self, request, transfer_id):
        me = _user_id(request)
        t = Transfer.objects.select_related("from_account", "to_account").filter(id=transfer_id).first()
        if t is None or me not in (t.from_account.owner_id, t.to_account.owner_id):
            raise ProblemError("transfer_not_found", "Перевод не найден", 404)
        return Response(transfer_out(t))


# ---------- карты ----------
MAX_CARDS_PER_ACCOUNT = 3


class CardListCreateView(APIView):
    def get(self, request):
        cards = Card.objects.filter(owner_id=_user_id(request)).exclude(status=CardStatus.CLOSED).order_by("created_at")
        return Response({"items": [card_out(c) for c in cards]})

    def post(self, request):
        body = _body(request)
        account_id = _uuid(body.get("account_id"), "account_id")
        brand = body.get("brand", "visa")
        if brand not in card_tools.BRANDS:
            raise _validation("brand", "visa или mastercard")
        holder = str(body.get("holder_name") or "CARD HOLDER").strip().upper()
        if not _NAME.match(holder):
            raise _validation("holder_name", "латиница, 2-26 символов")
        require_kyc(request.user.id)
        with transaction.atomic():
            account = Account.objects.select_for_update().filter(
                id=account_id, owner_id=_user_id(request), kind=AccountKind.CUSTOMER).first()
            if account is None:
                raise ProblemError("account_not_found", "Счёт не найден", 404)
            if account.status != AccountStatus.ACTIVE:
                raise ProblemError("account_frozen", "Операции по счёту приостановлены", 422)
            active = Card.objects.filter(account=account).exclude(status=CardStatus.CLOSED).count()
            if active >= MAX_CARDS_PER_ACCOUNT:
                raise ProblemError("limit_exceeded", f"Не больше {MAX_CARDS_PER_ACCOUNT} карт на счёт", 422)
            for _ in range(10):
                pan = card_tools.generate_pan(brand)
                if not Card.objects.filter(pan_hash=card_tools.pan_hash(pan)).exists():
                    break
            now = datetime.now(UTC)
            card = Card.objects.create(
                account=account, owner_id=_user_id(request), brand=brand, bin=pan[:6], last4=pan[-4:],
                pan_hash=card_tools.pan_hash(pan), expiry_month=now.month, expiry_year=now.year + 4,
                holder_name=holder,
            )
            write_audit(str(request.user.id), "card.issue", ("card", str(card.id)), {"brand": brand, "last4": card.last4})
        return Response(card_out(card, {"pan": pan, "cvv": card_tools.generate_cvv()}), status=201)


def _own_card(request, card_id) -> Card:
    card = Card.objects.filter(id=card_id, owner_id=_user_id(request)).first()
    if card is None or card.status == CardStatus.CLOSED:
        raise ProblemError("card_not_found", "Карта не найдена", 404)
    return card


class CardDetailView(APIView):
    def get(self, request, card_id):
        return Response(card_out(_own_card(request, card_id)))


class CardActionView(APIView):
    _TARGET = {"freeze": CardStatus.FROZEN, "unfreeze": CardStatus.ACTIVE, "close": CardStatus.CLOSED}

    def post(self, request, card_id, action):
        with transaction.atomic():
            card = Card.objects.select_for_update().filter(id=card_id, owner_id=_user_id(request)).first()
            if card is None or card.status == CardStatus.CLOSED:
                raise ProblemError("card_not_found", "Карта не найдена", 404)
            card.status = self._TARGET[action]
            card.save(update_fields=["status"])
            write_audit(str(request.user.id), f"card.{action}", ("card", str(card.id)), {"last4": card.last4})
        return Response(card_out(card))


class FreezeAllView(APIView):
    """Паника: заморозить все действующие карты клиента одним запросом (безопасный режим)."""

    def post(self, request):
        with transaction.atomic():
            n = Card.objects.filter(owner_id=_user_id(request), status=CardStatus.ACTIVE).update(status=CardStatus.FROZEN)
            write_audit(str(_user_id(request)), "safe_mode.freeze_all", ("user", str(_user_id(request))), {"cards": n})
        return Response({"frozen_cards": n})
