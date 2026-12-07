from django.contrib import admin

from .models import Reservation


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ('id', 'status', 'seats', 'price_per_seat', 'trip_id', 'passenger_id', 'expires_at', 'created_at')
    list_filter = ('status',)
    readonly_fields = ('id', 'trip_id', 'passenger_id', 'driver_id', 'created_at', 'updated_at')