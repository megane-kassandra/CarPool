from rest_framework import generics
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


class RegisterView(generics.CreateAPIView):

    serializer_class = RegisterSerializer

    permission_classes = [AllowAny]

    authentication_classes = []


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