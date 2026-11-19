from django.db import IntegrityError, transaction
from django.utils import timezone
from py_common.audit import write_audit
from py_common.drf_auth import JWTAuthentication, has_role
from py_common.problem import ProblemError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.users.models import KycStatus, User

from .models import KycApplication
from .serializers import DecisionSerializer, SubmitSerializer, application_out


class _Base(APIView):
    authentication_classes = [JWTAuthentication]


class ApplicationsView(_Base):
    """POST: клиент подаёт заявку. GET: очередь для оператора."""

    def get_permissions(self):
        return [(has_role("client") if self.request.method == "POST" else has_role("operator", "admin"))()]

    def post(self, request):
        s = SubmitSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            with transaction.atomic():
                user = User.objects.select_for_update().get(id=request.user.id, is_active=True)
                if user.kyc_status in (KycStatus.PENDING, KycStatus.APPROVED):
                    raise ProblemError("conflict", "Заявка уже подана или проверка пройдена", 409)
                app = KycApplication.objects.create(user=user, **d)
                user.kyc_status = KycStatus.PENDING
                user.save(update_fields=["kyc_status"])
                write_audit(str(user.id), "kyc.submit", ("kyc_application", str(app.id)))
        except IntegrityError:
            raise ProblemError(
                "validation_error", "Ошибка валидации", 422,
                errors=[{"field": "iin", "message": "Этот ИИН уже используется"}],
            ) from None
        return Response(application_out(app), status=201)

    def get(self, request):
        status = request.query_params.get("status")
        qs = KycApplication.objects.select_related("user")
        if status:
            if status not in KycApplication.Status.values:
                raise ProblemError("validation_error", "Ошибка валидации", 422,
                                   errors=[{"field": "status", "message": "pending, approved или rejected"}])
            qs = qs.filter(status=status)
        try:
            limit = min(max(int(request.query_params.get("limit", 100)), 1), 200)
        except ValueError:
            limit = 100
        return Response({"items": [application_out(a) for a in qs[:limit]]})


class MineView(_Base):
    permission_classes = [has_role("client")]

    def get(self, request):
        app = KycApplication.objects.select_related("user").filter(user_id=request.user.id).first()
        return Response({"item": application_out(app) if app else None})


class DecisionView(_Base):
    permission_classes = [has_role("operator", "admin")]

    def post(self, request, application_id):
        s = DecisionSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        with transaction.atomic():
            app = KycApplication.objects.select_for_update().select_related("user").filter(id=application_id).first()
            if app is None:
                raise ProblemError("not_found", "Не найдено", 404)
            if app.status != KycApplication.Status.PENDING:
                raise ProblemError("conflict", "Решение по этой заявке уже принято", 409)
            if str(app.user_id) == str(request.user.id):
                raise ProblemError("forbidden", "Нельзя решать по собственной заявке", 403)
            app.status = d["decision"]
            app.reason = d["reason"]
            app.decided_at = timezone.now()
            app.decided_by = request.user.id
            app.save(update_fields=["status", "reason", "decided_at", "decided_by"])
            User.objects.filter(id=app.user_id).update(kyc_status=d["decision"])
            write_audit(str(request.user.id), "kyc.decision", ("kyc_application", str(app.id)),
                        {"decision": d["decision"], "user_id": str(app.user_id)})
        return Response(application_out(app))
