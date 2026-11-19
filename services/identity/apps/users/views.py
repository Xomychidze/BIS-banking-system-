from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.db import IntegrityError, transaction
from django.utils import timezone
from py_common.audit import write_audit
from py_common.drf_auth import JWTAuthentication
from py_common.jwt import ACCESS_TTL, issue_access_token
from py_common.problem import ProblemError, problem_response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import throttle, tokens
from .models import User
from .serializers import LoginSerializer, RegisterSerializer, UserSerializer

_dummy_hash = None


def _burn_time(password: str) -> None:
    """Для несуществующего email тратим столько же времени, сколько на реальный хеш (против перебора email)."""
    global _dummy_hash
    if _dummy_hash is None:
        _dummy_hash = make_password("dummy-password-for-timing")
    check_password(password, _dummy_hash)


def _access_response(user, new_refresh: str | None, status=200) -> Response:
    response = Response({"access_token": issue_access_token(str(user.id), user.role), "expires_in": ACCESS_TTL}, status=status)
    if new_refresh is None:
        return response
    response.set_cookie(
        tokens.COOKIE_NAME,
        new_refresh,
        max_age=int(tokens.refresh_ttl().total_seconds()),
        httponly=True,
        secure=not settings.DEBUG,
        samesite="Strict",
        path=tokens.COOKIE_PATH,
    )
    return response


def _clear_cookie(response: Response) -> Response:
    response.delete_cookie(tokens.COOKIE_NAME, path=tokens.COOKIE_PATH, samesite="Strict")
    return response


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            with transaction.atomic():
                user = User.objects.create_user(data["email"], data["password"], full_name=data["full_name"])
                write_audit(str(user.id), "auth.register", ("user", str(user.id)))
        except IntegrityError:  # уникальность проверяет БД, а не «сначала SELECT»: нет гонки
            raise ProblemError(
                "validation_error", "Ошибка валидации", 422,
                errors=[{"field": "email", "message": "Этот email уже зарегистрирован"}],
            ) from None
        return Response(UserSerializer(user).data, status=201)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email, password = serializer.validated_data["email"], serializer.validated_data["password"]
        throttle.check_login_allowed(email)

        user = User.objects.filter(email=email, is_active=True).first()
        if user is None:
            _burn_time(password)
        ok = user is not None and user.check_password(password)

        if not ok:
            # Аудит неудачи пишем и коммитим ДО выброса ошибки, иначе откат его сотрёт
            with transaction.atomic():
                write_audit(str(user.id) if user else "anonymous", "auth.login_failed",
                            ("user", str(user.id) if user else ""), {"email": email[:254]})
            raise ProblemError("unauthorized", "Неверный email или пароль", 401)

        with transaction.atomic():
            user.last_login = timezone.now()
            user.save(update_fields=["last_login"])
            raw = tokens.issue_refresh(user)
            write_audit(str(user.id), "auth.login", ("user", str(user.id)))
        return _access_response(user, raw)


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        try:
            user, raw = tokens.rotate_refresh(request.COOKIES.get(tokens.COOKIE_NAME))
        except ProblemError as exc:
            # Плохой токен: убираем cookie, фронт отправит на вход
            return _clear_cookie(problem_response(request, exc.status, exc.code, exc.title))
        return _access_response(user, raw)


class LogoutView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]  # access мог истечь, выходить всё равно должно получаться

    def post(self, request):
        tokens.revoke_family(request.COOKIES.get(tokens.COOKIE_NAME))
        return _clear_cookie(Response(status=204))


class MeView(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = User.objects.filter(id=request.user.id, is_active=True).first()
        if user is None:
            raise ProblemError("unauthorized", "Требуется вход", 401)
        return Response(UserSerializer(user).data)
