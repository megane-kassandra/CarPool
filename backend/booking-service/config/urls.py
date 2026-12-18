from django.contrib import admin
from django.urls import include, path
from bookings.pages import confirmation, current_trip, home, reservation_history

urlpatterns = [
    path('', home, name='home'),
    path('reservations/confirmed/', reservation_history, name='reservation-history-page'),
    path('reservations/<uuid:reservation_id>/confirmed/', confirmation, name='reservation-confirmed-detail-page'),
    path('current-trip/', current_trip, name='current-trip-page'),
    path('reservations/<uuid:reservation_id>/current-trip/', current_trip, name='reservation-current-trip-page'),
    path('admin/', admin.site.urls),
    path('', include('bookings.urls')),
]
