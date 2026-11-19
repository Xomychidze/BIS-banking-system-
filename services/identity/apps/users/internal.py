"""Внутренний API для bank. НЕ публикуется наружу (Caddy не должен проксировать /internal/*).
Защита: общий секрет в заголовке X-Service-Key (сравнение за постоянное время)."""
import hmac
import os

from py_common.problem import ProblemError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import User


class UserKycView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]  # проверка ключа ниже: сервис, а не пользователь

    def get(self, request, user_id):
        expected = os.environ.get("INTERNAL_SERVICE_KEY", "")
        given = request.headers.get("X-Service-Key", "")
        if not expected or not hmac.compare_digest(given.encode(), expected.encode()):
            raise ProblemError("forbidden", "Доступ запрещён", 403)
        user = User.objects.filter(id=user_id).only("id", "kyc_status", "is_active").first()
        if user is None:
            raise ProblemError("not_found", "Не найдено", 404)
        return Response({"user_id": str(user.id), "kyc_status": user.kyc_status, "is_active": user.is_active})
