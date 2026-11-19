import uuid

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models.functions import Lower


class Role(models.TextChoices):
    CLIENT = "client"
    OPERATOR = "operator"
    ADMIN = "admin"


class KycStatus(models.TextChoices):
    NONE = "none"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class UserManager(BaseUserManager):
    def create_user(self, email: str, password: str, **extra):
        user = self.model(email=email.strip().lower(), **extra)
        user.set_password(password)  # Argon2id (см. PASSWORD_HASHERS)
        user.save(using=self._db)
        return user


class User(AbstractBaseUser):
    """Пользователь банка. Без PermissionsMixin: права у нас через role."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(max_length=254, unique=True)
    full_name = models.CharField(max_length=200, blank=True, default="")
    role = models.CharField(max_length=16, choices=Role.choices, default=Role.CLIENT)
    kyc_status = models.CharField(max_length=16, choices=KycStatus.choices, default=KycStatus.NONE)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    USERNAME_FIELD = "email"
    objects = UserManager()

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(condition=models.Q(email=Lower("email")), name="users_email_lowercase"),
        ]


class RefreshToken(models.Model):
    """Refresh-токен. В БД только sha256-хеш; сам токен знает лишь браузер (cookie).

    family_id объединяет цепочку ротаций. Повторное предъявление уже
    использованного токена = кража: отзываем всю семью.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="refresh_tokens")
    family_id = models.UUIDField(db_index=True)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "refresh_tokens"
