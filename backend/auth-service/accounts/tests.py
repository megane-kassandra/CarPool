from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import AuthUser
from .serializers import normalize_phone

STRONG_PASSWORD = "Covoiturage#2026"


class NormalizePhoneTests(APITestCase):

    def test_local_number_gets_cameroon_prefix(self):
        self.assertEqual(normalize_phone("699 00 11 22"), "+237699001122")

    def test_00_prefix_becomes_plus(self):
        self.assertEqual(normalize_phone("00237699001122"), "+237699001122")

    def test_separators_removed(self):
        self.assertEqual(normalize_phone("+237-699.00.11.22"), "+237699001122")


class AuthFlowTests(APITestCase):

    def register(self, **overrides):
        payload = {
            "phone_number": "699001122",
            "account_type": "INDIVIDUAL",
            "password": STRONG_PASSWORD,
            "password_confirm": STRONG_PASSWORD,
        }
        payload.update(overrides)
        return self.client.post(reverse("register"), payload, format="json")

    def login(self, phone="699001122", password=STRONG_PASSWORD):
        return self.client.post(
            reverse("login"),
            {"phone_number": phone, "password": password},
            format="json",
        )

    # --- Inscription ---
    def test_register_success_normalizes_phone(self):
        response = self.register()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(AuthUser.objects.filter(phone_number="+237699001122").exists())
        self.assertNotIn("password", response.data)

    def test_register_duplicate_phone_rejected(self):
        self.register()
        response = self.register(phone_number="+237 699 00 11 22")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone_number", response.data)

    def test_register_password_mismatch_rejected(self):
        response = self.register(password_confirm="Autre#Mot2Passe")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password_confirm", response.data)

    def test_register_invalid_phone_rejected(self):
        response = self.register(phone_number="abc123")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("phone_number", response.data)

    def test_register_weak_password_rejected(self):
        response = self.register(password="12345678", password_confirm="12345678")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("password", response.data)

    def test_register_invalid_account_type_rejected(self):
        response = self.register(account_type="ADMIN")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    # --- Connexion ---
    def test_login_returns_tokens_and_account_type_claim(self):
        self.register(account_type="COMPANY")
        response = self.login()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["account_type"], "COMPANY")
        claims = AccessToken(response.data["access"])
        self.assertEqual(claims["account_type"], "COMPANY")

    def test_login_accepts_formatted_phone(self):
        self.register()
        response = self.login(phone="699 00 11 22")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_login_wrong_password_rejected(self):
        self.register()
        response = self.login(password="Mauvais#Passe1")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    # --- Profil courant ---
    def test_me_requires_authentication(self):
        response = self.client.get(reverse("current_user"))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_returns_current_user(self):
        self.register()
        access = self.login().data["access"]
        response = self.client.get(
            reverse("current_user"), HTTP_AUTHORIZATION=f"Bearer {access}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["phone_number"], "+237699001122")

    # --- Rafraîchissement ---
    def test_refresh_returns_new_access_token(self):
        self.register()
        refresh = self.login().data["refresh"]
        response = self.client.post(
            reverse("token_refresh"), {"refresh": refresh}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)