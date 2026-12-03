"""HTTP безопасного режима: личный дневной лимит и доверенные получатели. Чужое = 404."""
import uuid

from apps.common.clock import bank_now
from apps.core.services import public
from django.db import IntegrityError, transaction
from py_common.audit import write_audit
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import MAX_TRUSTED_RECIPIENTS, SafeModeSettings, TrustedRecipient

BASE = "KZT"


def _validation(field, message):
    return ProblemError("validation_error", "Ошибка валидации", 422, errors=[{"field": field, "message": message}])


def _recipient_out(r: TrustedRecipient) -> dict:
    return {"id": str(r.id), "account_id": str(r.recipient_account_id),
            "account_number": public.account_number(r.recipient_account_id),
            "created_at": r.created_at.isoformat().replace("+00:00", "Z")}


def _spent(user_id) -> int:
    return public.spent_last_24h(user_id)


def settings_out(user_id) -> dict:
    cfg = SafeModeSettings.objects.filter(client_id=user_id).first()
    limit = cfg.daily_limit_minor if cfg and cfg.enabled else None
    spent = _spent(user_id)
    return {
        "enabled": bool(cfg and cfg.enabled),
        "daily_limit": {"amount_minor": limit, "currency": BASE} if limit is not None else None,
        "spent_24h": {"amount_minor": spent, "currency": BASE},
        "remaining": {"amount_minor": max(0, limit - spent), "currency": BASE} if limit is not None else None,
        "trusted_recipients": [_recipient_out(r) for r in TrustedRecipient.objects.filter(client_id=user_id).order_by("created_at")],
    }


class SafeModeView(APIView):
    def get(self, request):
        return Response(settings_out(request.user.id))

    def put(self, request):
        body = request.data
        if not isinstance(body, dict):
            raise _validation("body", "ожидается JSON-объект")
        enabled = body.get("enabled", True)
        if not isinstance(enabled, bool):
            raise _validation("enabled", "true или false")
        limit_raw = body.get("daily_limit")
        limit = None
        if limit_raw is not None:
            if (not isinstance(limit_raw, dict) or isinstance(limit_raw.get("amount_minor"), bool)
                    or not isinstance(limit_raw.get("amount_minor"), int) or limit_raw.get("currency") != BASE):
                raise _validation("daily_limit", "ожидается {amount_minor (целое), currency: KZT} или null")
            limit = limit_raw["amount_minor"]
            if not 100_00 <= limit <= 100_000_000_00:
                raise _validation("daily_limit.amount_minor", "лимит от 100 до 100 000 000 ₸")
        uid = request.user.id
        with transaction.atomic():
            cfg = SafeModeSettings.objects.select_for_update().filter(client_id=uid).first()
            if cfg is None:
                SafeModeSettings.objects.create(client_id=uid, daily_limit_minor=limit, enabled=enabled, updated_at=bank_now())
            else:
                cfg.daily_limit_minor, cfg.enabled, cfg.updated_at = limit, enabled, bank_now()
                cfg.save(update_fields=["daily_limit_minor", "enabled", "updated_at"])
            write_audit(str(uid), "safe_mode.update", ("safe_mode", str(uid)),
                        {"enabled": enabled, "daily_limit_minor": limit})
        return Response(settings_out(uid))


class TrustedRecipientsView(APIView):
    def get(self, request):
        return Response({"items": settings_out(request.user.id)["trusted_recipients"]})

    def post(self, request):
        body = request.data if isinstance(request.data, dict) else {}
        try:
            account_id = uuid.UUID(str(body.get("account_id")))
        except ValueError:
            raise _validation("account_id", "ожидается uuid") from None
        uid = request.user.id
        number = public.account_number(account_id)
        if number is None:  # нет такого или служебный: ответ один и тот же
            raise ProblemError("account_not_found", "Счёт не найден", 404)
        try:
            with transaction.atomic():
                r = TrustedRecipient.objects.create(client_id=uid, recipient_account_id=account_id)
                write_audit(str(uid), "safe_mode.trust_add", ("account", str(account_id)), {})
        except IntegrityError as exc:
            text = str(exc)
            if "trusted_self" in text:
                raise _validation("account_id", "нельзя добавить свой счёт") from None
            if "trusted_limit" in text:
                raise ProblemError("limit_exceeded", f"Не больше {MAX_TRUSTED_RECIPIENTS} доверенных получателей", 422) from None
            if "pair_uniq" in text:
                raise ProblemError("conflict", "Получатель уже в списке", 409) from None
            raise
        except Exception as exc:  # триггеры БД поднимают ZS001/ZS002 как DatabaseError/InternalError
            text = str(exc)
            if "trusted_self" in text:
                raise _validation("account_id", "нельзя добавить свой счёт") from None
            if "trusted_limit" in text:
                raise ProblemError("limit_exceeded", f"Не больше {MAX_TRUSTED_RECIPIENTS} доверенных получателей", 422) from None
            raise
        return Response(_recipient_out(r), status=201)


class TrustedRecipientDetailView(APIView):
    def delete(self, request, recipient_id):
        with transaction.atomic():
            deleted, _ = TrustedRecipient.objects.filter(id=recipient_id, client_id=request.user.id).delete()
            if not deleted:
                raise ProblemError("not_found", "Получатель не найден", 404)
            write_audit(str(request.user.id), "safe_mode.trust_remove", ("trusted_recipient", str(recipient_id)), {})
        return Response(status=204)
