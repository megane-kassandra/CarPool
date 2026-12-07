from django.urls import path

from . import views

urlpatterns = [
    path('api/v1/locations/', views.LocalityListView.as_view(), name='locality-list'),
    path('api/v1/trips/', views.TripListCreateView.as_view(), name='trip-list'),
    path('api/v1/trips/mine/', views.MyTripsView.as_view(), name='trip-mine'),
    path('api/v1/trips/<uuid:pk>/', views.TripDetailView.as_view(), name='trip-detail'),
    path('api/v1/trips/<uuid:pk>/cancel/', views.TripCancelView.as_view(), name='trip-cancel'),
        # Internes (service à service)
    path('internal/trips/<uuid:pk>/reserve/', views.SeatsReserveView.as_view(), name='seats-reserve'),
    path('internal/trips/<uuid:pk>/release/', views.SeatsReleaseView.as_view(), name='seats-release'),
]