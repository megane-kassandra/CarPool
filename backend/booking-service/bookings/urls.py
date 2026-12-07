from django.urls import path

from . import views

urlpatterns = [
    path('api/v1/reservations/', views.ReservationListCreateView.as_view(), name='reservation-list'),
    path('api/v1/reservations/received/', views.ReceivedReservationsView.as_view(), name='reservation-received'),
    path('api/v1/reservations/<uuid:pk>/', views.ReservationDetailView.as_view(), name='reservation-detail'),
    path('api/v1/reservations/<uuid:pk>/pay/', views.ReservationPayView.as_view(), name='reservation-pay'),
    path('api/v1/reservations/<uuid:pk>/cancel/', views.ReservationCancelView.as_view(), name='reservation-cancel'),
    path('internal/reservations/<uuid:pk>/', views.InternalReservationView.as_view(), name='internal-reservation'),
]