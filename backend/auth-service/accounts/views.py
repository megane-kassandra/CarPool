import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

import requests
from django.conf import settings
from django.utils import timezone
from rest_framework import generics, serializers
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView
)

from .serializers import (
    RegisterSerializer,
    CarPoolTokenObtainPairSerializer,
    FaceLoginSerializer,
)

from django.contrib.auth import get_user_model
from rest_framework.parsers import MultiPartParser

from . import user_client
from .models import PhoneOTP

logger = logging.getLogger(__name__)


class RegisterView(generics.CreateAPIView):

    serializer_class = RegisterSerializer

    permission_classes = [AllowAny]

    authentication_classes = []


class PhoneVerificationStartView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        user = get_user_model().objects.filter(pk=request.user.id).first()
        if user is None:
            return Response({'detail': 'Compte introuvable.'}, status=404)
        if user.phone_verified:
            return Response({'phone_verified': True})
        existing = PhoneOTP.objects.filter(user=user).first()
        if existing and existing.created_at > timezone.now() - timedelta(seconds=60):
            return Response({'detail': 'Attendez une minute avant de demander un nouveau code.'}, status=429)
        code = f'{secrets.randbelow(1_000_000):06d}'
        expires_at = timezone.now() + timedelta(minutes=5)
        provider_url = getattr(settings, 'SMS_PROVIDER_URL', '')
        provider_token = getattr(settings, 'SMS_PROVIDER_TOKEN', '')
        delivery = 'sms'
        if provider_url and provider_token:
            try:
                response = requests.post(
                    provider_url,
                    json={'to': user.phone_number, 'message': f'Votre code CarPool : {code}'},
                    headers={'Authorization': f'Bearer {provider_token}'}, timeout=8,
                )
            except requests.RequestException:
                return Response({'detail': 'Service SMS indisponible.'}, status=503)
            if response.status_code >= 300:
                return Response({'detail': 'Le code n’a pas pu être envoyé.'}, status=503)
        elif settings.DEBUG:
            logger.warning('Code de vérification téléphone pour %s : %s', user.phone_number, code)
            delivery = 'terminal'
        else:
            return Response({'detail': 'Aucun fournisseur SMS n’est configuré.'}, status=503)
        PhoneOTP.objects.update_or_create(
            user=user,
            defaults={'code_digest': hashlib.sha256(code.encode()).hexdigest(),
                      'expires_at': expires_at, 'attempts': 0},
        )
        detail = (
            'Code généré. Consultez le terminal du service Auth.'
            if delivery == 'terminal' else 'Code envoyé par SMS.'
        )
        return Response({'detail': detail, 'delivery': delivery, 'expires_at': expires_at}, status=202)


class PhoneVerificationConfirmView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        class CodeSerializer(serializers.Serializer):
            code = serializers.RegexField(r'^\d{6}$')

        serializer = CodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = get_user_model().objects.filter(pk=request.user.id).first()
        if user is None:
            return Response({'detail': 'Compte introuvable.'}, status=404)
        otp = PhoneOTP.objects.filter(user=user).first()
        if otp is None or otp.expires_at <= timezone.now() or otp.attempts >= 5:
            PhoneOTP.objects.filter(user=user).delete()
            return Response({'detail': 'Code absent ou expiré.'}, status=400)
        submitted = hashlib.sha256(serializer.validated_data['code'].encode()).hexdigest()
        if not hmac.compare_digest(otp.code_digest, submitted):
            otp.attempts += 1
            otp.save(update_fields=['attempts'])
            return Response({'detail': 'Code incorrect.'}, status=400)
        user.phone_verified = True
        user.save(update_fields=['phone_verified'])
        PhoneOTP.objects.filter(pk=otp.pk).delete()
        return Response({'phone_verified': True, 'detail': 'Numéro vérifié. Reconnectez-vous pour renouveler votre jeton.'})


class LoginView(TokenObtainPairView):

    serializer_class = CarPoolTokenObtainPairSerializer

    permission_classes = [AllowAny]

    authentication_classes = []


class RefreshView(TokenRefreshView):

    permission_classes = [AllowAny]

    authentication_classes = []


class CurrentUserView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):

        user = request.user

        return Response({
            "id": str(user.id),
            "phone_number": user.phone_number,
            "account_type": user.account_type,
            "individual_role": user.individual_role,
            "phone_verified": user.phone_verified,
        })
        
User = get_user_model()

# Même message pour « compte inconnu », « option désactivée » et « visage différent » :
# on ne révèle pas si un numéro possède un compte.
FACE_LOGIN_FAILED = {"detail": "Connexion par visage impossible. Utilisez votre mot de passe."}


class FaceLoginView(APIView):
    """POST /login/face/ : numéro + image prise par la caméra -> mêmes jetons que /login/."""

    permission_classes = [AllowAny]
    authentication_classes = []
    parser_classes = [MultiPartParser]

    def post(self, request):
        s = FaceLoginSerializer(data=request.data)
        s.is_valid(raise_exception=True)

        user = User.objects.filter(
            phone_number=s.validated_data["phone_number"], is_active=True
        ).first()
        if user is None:
            return Response(FACE_LOGIN_FAILED, status=401)

        try:
            result = user_client.verify_face(user.id, s.validated_data["capture"])
        except user_client.UserServiceUnavailable:
            return Response(
                {"detail": "Reconnaissance faciale indisponible. Utilisez votre mot de passe."},
                status=503,
            )

        if result.get("match") is True:
            refresh = CarPoolTokenObtainPairSerializer.get_token(user)
            return Response({
                "refresh": str(refresh),
                "access": str(refresh.access_token),
                "user": {
                    "id": str(user.id),
                    "phone_number": user.phone_number,
                    "account_type": user.account_type,
                    "individual_role": user.individual_role,
                    "phone_verified": user.phone_verified,
                },
            })

        reason = result.get("reason")
        if reason == "locked":
            return Response(
                {"detail": "Trop de tentatives. Utilisez votre mot de passe ou réessayez plus tard."},
                status=429,
            )
        if reason == "no_face":
            return Response({"detail": "Aucun visage détecté. Placez votre visage face à la caméra."},
                            status=400)
        return Response(FACE_LOGIN_FAILED, status=401)
