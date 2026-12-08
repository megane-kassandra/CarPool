from django.contrib import admin

from .models import IncidentReport, Notification, Reservation, SOSAlert, TripReview


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ('id', 'status', 'seats', 'price_per_seat', 'trip_id', 'passenger_id', 'expires_at', 'created_at')
    list_filter = ('status',)
    readonly_fields = ('id', 'trip_id', 'passenger_id', 'driver_id', 'created_at', 'updated_at')


@admin.register(IncidentReport)
class IncidentReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'category', 'status', 'reservation', 'reporter_id', 'created_at')
    list_filter = ('category', 'status', 'created_at')
    search_fields = ('id', 'description', 'reporter_id', 'reservation__id')
    readonly_fields = ('id', 'reservation', 'reporter_id', 'category', 'description', 'created_at')
    fields = ('id', 'reservation', 'reporter_id', 'category', 'description',
              'status', 'resolution_note', 'created_at', 'updated_at')


@admin.register(TripReview)
class TripReviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'rating', 'reviewer_id', 'reviewed_user_id', 'reservation', 'created_at')
    list_filter = ('rating', 'created_at')
    search_fields = ('reviewer_id', 'reviewed_user_id', 'comment', 'reservation__id')
    readonly_fields = ('id', 'reservation', 'reviewer_id', 'reviewed_user_id',
                       'rating', 'comment', 'created_at')


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ('id', 'user_id', 'event', 'reservation', 'created_at', 'read_at')
    list_filter = ('event', 'created_at')
    search_fields = ('user_id', 'message', 'reservation__id')
    readonly_fields = ('id', 'user_id', 'reservation', 'event', 'message', 'created_at', 'read_at')


@admin.register(SOSAlert)
class SOSAlertAdmin(admin.ModelAdmin):
    list_display = ('id', 'status', 'reservation', 'reporter_id', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('id', 'reporter_id', 'reservation__id', 'message')
    readonly_fields = ('id', 'reservation', 'reporter_id', 'latitude', 'longitude', 'message', 'created_at')
