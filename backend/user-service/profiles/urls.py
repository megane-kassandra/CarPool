from django.urls import path

from . import views

urlpatterns = [
    path('api/v1/users/me/', views.MyProfileView.as_view()),
    path('api/v1/users/<uuid:user_id>/', views.ProfileDetailView.as_view()),
    path('api/v1/users/me/photo/', views.MyPhotoView.as_view()),
    path('api/v1/users/me/identity-document/', views.MyIdentityDocumentView.as_view()),
    path('api/v1/users/me/face-login/', views.FaceLoginSettingView.as_view()),
    path('internal/users/<uuid:user_id>/face-verify/', views.InternalFaceVerifyView.as_view()),
    path('internal/users/<uuid:user_id>/card/', views.InternalCardView.as_view()),
    path('internal/users/<uuid:user_id>/photo/', views.InternalPhotoView.as_view()),
    path('internal/users/<uuid:user_id>/ratings/', views.InternalRatingView.as_view()),
]
