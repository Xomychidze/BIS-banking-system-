"""DRF: аутентификация по Bearer JWT (общая для identity и bank) и проверка роли."""
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from py_common.jwt import TokenError, verify_access_token


class TokenUser:
    """Лёгкий «пользователь» из токена, без обращения к БД."""

    is_authenticated = True
    is_anonymous = False
    is_active = True

    def __init__(self, claims: dict):
        self.id = claims["sub"]
        self.pk = self.id
        self.role = claims["role"]
        self.claims = claims


class JWTAuthentication(BaseAuthentication):
    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != b"bearer":
            return None  # заголовка нет: дальше решит IsAuthenticated (будет 401)
        if len(parts) != 2:
            raise AuthenticationFailed("Некорректный заголовок Authorization")
        try:
            claims = verify_access_token(parts[1].decode("ascii"))
        except (TokenError, UnicodeDecodeError):
            raise AuthenticationFailed("Токен недействителен или истёк") from None
        return TokenUser(claims), claims

    def authenticate_header(self, request):
        # Наличие заголовка заставляет DRF отвечать 401, а не 403
        return 'Bearer realm="api"'


def has_role(*roles: str):
    class _HasRole(BasePermission):
        def has_permission(self, request, view):
            user = request.user
            return bool(user and user.is_authenticated and getattr(user, "role", None) in roles)

    return _HasRole
