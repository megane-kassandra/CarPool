from django.urls import path

from .views import (
    RegisterView,
    LoginView,
    RefreshView,
    CurrentUserView,
    FaceLoginView,
    PhoneVerificationStartView,
    PhoneVerificationConfirmView,
)


urlpatterns = [

    path(
        "register/",
        RegisterView.as_view(),
        name="register"
    ),

    path(
        "login/",
        LoginView.as_view(),
        name="login"
    ),

    path(
        "token/refresh/",
        RefreshView.as_view(),
        name="token_refresh"
    ),

    path(
        "me/",
        CurrentUserView.as_view(),
        name="current_user"
    ),
    
    path(
        "login/face/",
        FaceLoginView.as_view(),
        name="login_face"
    ),
    path('phone-verification/start/', PhoneVerificationStartView.as_view(), name='phone-verification-start'),
    path('phone-verification/confirm/', PhoneVerificationConfirmView.as_view(), name='phone-verification-confirm'),

]
