from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import AccessToken

from .models import AuthUser
from .serializers import normalize_phone

from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile

from .user_client import UserServiceUnavailable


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
        
        
def capture(content=b"FACE:alice", content_type="image/jpeg"):
    return SimpleUploadedFile("capture.jpg", content, content_type=content_type)


class FaceLoginTests(APITestCase):

    def setUp(self):
        self.user = AuthUser.objects.create_user(
            "+237699001122", STRONG_PASSWORD, account_type="DRIVER"
        )
        p = patch("accounts.user_client.verify_face")
        self.verify = p.start()
        self.addCleanup(p.stop)
        self.verify.return_value = {"match": True, "reason": ""}

    def face_login(self, phone="699001122", **kwargs):
        data = {"phone_number": phone, "capture": capture()}
        data.update(kwargs)
        data = {k: v for k, v in data.items() if v is not None}
        return self.client.post(reverse("login_face"), data, format="multipart")

    def test_match_returns_same_tokens_as_password_login(self):
        r = self.face_login()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(AccessToken(r.data["access"])["account_type"], "DRIVER")
        self.assertEqual(r.data["user"]["id"], str(self.user.id))
        self.assertIn("refresh", r.data)

    def test_tokens_work_on_protected_route(self):
        access = self.face_login().data["access"]
        me = self.client.get(reverse("current_user"), HTTP_AUTHORIZATION=f"Bearer {access}")
        self.assertEqual(me.status_code, 200)
        self.assertEqual(me.data["phone_number"], "+237699001122")

    def test_user_service_is_asked_about_the_right_account(self):
        self.face_login()
        self.assertEqual(self.verify.call_args.args[0], self.user.id)

    def test_formatted_phone_is_accepted(self):
        self.assertEqual(self.face_login(phone="699 00 11 22").status_code, 200)

    def test_no_match_is_refused(self):
        self.verify.return_value = {"match": False, "reason": "no_match"}
        r = self.face_login()
        self.assertEqual(r.status_code, 401)
        self.assertNotIn("access", r.data)

    def test_disabled_option_looks_like_no_match(self):
        self.verify.return_value = {"match": False, "reason": "not_enabled"}
        a = self.face_login()
        self.verify.return_value = {"match": False, "reason": "no_match"}
        b = self.face_login()
        self.assertEqual(a.status_code, b.status_code)
        self.assertEqual(a.data, b.data)

    def test_unknown_phone_looks_like_no_match_and_asks_nobody(self):
        r = self.face_login(phone="699999999")
        self.assertEqual(r.status_code, 401)
        self.verify.assert_not_called()

    def test_inactive_account_refused(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.face_login().status_code, 401)
        self.verify.assert_not_called()

    def test_locked_returns_429(self):
        self.verify.return_value = {"match": False, "reason": "locked"}
        self.assertEqual(self.face_login().status_code, 429)

    def test_no_face_returns_400(self):
        self.verify.return_value = {"match": False, "reason": "no_face"}
        self.assertEqual(self.face_login().status_code, 400)

    def test_user_service_down_returns_503(self):
        self.verify.side_effect = UserServiceUnavailable()
        r = self.face_login()
        self.assertEqual(r.status_code, 503)
        self.assertNotIn("access", r.data)

    def test_missing_capture_refused(self):
        self.assertEqual(self.face_login(capture=None).status_code, 400)

    def test_missing_phone_refused(self):
        self.assertEqual(self.face_login(phone=None).status_code, 400)

    def test_wrong_image_format_refused(self):
        r = self.face_login(capture=capture(content_type="image/gif"))
        self.assertEqual(r.status_code, 400)
        self.verify.assert_not_called()

    def test_password_login_still_works(self):
        r = self.client.post(
            reverse("login"),
            {"phone_number": "699001122", "password": STRONG_PASSWORD},
            format="json",
        )
        self.assertEqual(r.status_code, 200)