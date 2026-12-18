from django.urls import path

from . import views

urlpatterns = [
    path('api/v1/reservations/', views.ReservationListCreateView.as_view(), name='reservation-list'),
    path('api/v1/reservations/received/', views.ReceivedReservationsView.as_view(), name='reservation-received'),
    path('api/v1/reservations/received/with-passengers/', views.ReceivedReservationsWithPassengersView.as_view(), name='reservation-received-with-passengers'),
    path('api/v1/reservations/<uuid:pk>/participant/', views.ReservationParticipantView.as_view(), name='reservation-participant'),
    path('api/v1/reservations/<uuid:pk>/participants/', views.ReservationParticipantsView.as_view(), name='reservation-participants'),
    path('api/v1/reservations/<uuid:pk>/participants/<uuid:user_id>/photo/', views.ReservationParticipantPhotoView.as_view(), name='reservation-participant-photo'),
    path('api/v1/reservations/<uuid:pk>/', views.ReservationDetailView.as_view(), name='reservation-detail'),
    path('api/v1/reservations/<uuid:pk>/pay/', views.ReservationPayView.as_view(), name='reservation-pay'),
    path('api/v1/reservations/<uuid:pk>/departure-code/', views.DepartureCodeView.as_view(), name='reservation-departure-code'),
    path('api/v1/reservations/<uuid:pk>/verify-departure-code/', views.DepartureCodeVerifyView.as_view(), name='reservation-verify-departure-code'),
    path('api/v1/reservations/<uuid:pk>/cancel/', views.ReservationCancelView.as_view(), name='reservation-cancel'),
    path('api/v1/reports/', views.IncidentReportListCreateView.as_view(), name='incident-report-list-create'),
    path('api/v1/reservations/<uuid:pk>/review/', views.ReservationReviewView.as_view(), name='reservation-review'),
    path('api/v1/users/<uuid:user_id>/reviews/', views.UserReviewListView.as_view(), name='user-reviews'),
    path('api/v1/notifications/', views.NotificationListView.as_view(), name='notification-list'),
    path('api/v1/notifications/<uuid:pk>/read/', views.NotificationReadView.as_view(), name='notification-read'),
    path('api/v1/reservations/<uuid:pk>/sos/', views.ReservationSOSView.as_view(), name='reservation-sos'),
    path('internal/reservations/<uuid:pk>/', views.InternalReservationView.as_view(), name='internal-reservation'),
    path('internal/trips/<uuid:trip_id>/complete/', views.InternalTripCompleteView.as_view(), name='internal-trip-complete'),
    path('internal/trips/<uuid:trip_id>/participants/<uuid:user_id>/tracking-access/', views.InternalTripTrackingAccessView.as_view(), name='internal-trip-tracking-access'),
    path('internal/trips/<uuid:trip_id>/driver-changed/', views.InternalTripDriverChangedView.as_view(), name='internal-trip-driver-changed'),
    path('internal/trips/<uuid:trip_id>/cancelled/', views.InternalTripCancelledView.as_view(), name='internal-trip-cancelled'),
]
