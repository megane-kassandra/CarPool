import uuid

from django.db import models
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.utils import timezone


class UserManager(BaseUserManager):

    def create_user(self, phone_number, password=None, **extra_fields):

        if not phone_number:
            raise ValueError("Le numéro de téléphone est obligatoire.")

        phone_number = phone_number.strip()

        user = self.model(
            phone_number=phone_number,
            **extra_fields
        )

        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()

        user.save(using=self._db)

        return user

    def create_superuser(self, phone_number, password=None, **extra_fields):

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("Le superutilisateur doit avoir is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Le superutilisateur doit avoir is_superuser=True.")

        return self.create_user(
            phone_number,
            password,
            **extra_fields
        )


class AuthUser(AbstractBaseUser, PermissionsMixin):

    class AccountType(models.TextChoices):
        INDIVIDUAL = "INDIVIDUAL", "Compte individuel"
        COMPANY = "COMPANY", "Compte compagnie"

    class IndividualRole(models.TextChoices):
        PASSENGER = "PASSENGER", "Passager"
        DRIVER = "DRIVER", "Conducteur"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False
    )

    phone_number = models.CharField(
        max_length=20,
        unique=True
    )

    account_type = models.CharField(
        max_length=12,
        choices=AccountType.choices,
        default=AccountType.INDIVIDUAL
    )

    individual_role = models.CharField(
        max_length=10,
        choices=IndividualRole.choices,
        null=True,
        blank=True,
    )

    phone_verified = models.BooleanField(default=False)

    is_active = models.BooleanField(default=True)

    is_staff = models.BooleanField(default=False)

    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()

    USERNAME_FIELD = "phone_number"

    REQUIRED_FIELDS = []

    def __str__(self):
        return self.phone_number


class PhoneOTP(models.Model):
    user = models.OneToOneField(AuthUser, on_delete=models.CASCADE, related_name='phone_otp')
    code_digest = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now=True)
