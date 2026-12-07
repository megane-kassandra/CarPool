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
    CarPoolTokenObtainPairSerializer
)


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