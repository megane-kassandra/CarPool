from django.contrib import admin

from .models import Locality, LocalityNeighbor, Trip


@admin.register(Locality)
class LocalityAdmin(admin.ModelAdmin):
    list_display = ('name', 'region', 'is_active')
    search_fields = ('name',)


@admin.register(LocalityNeighbor)
class LocalityNeighborAdmin(admin.ModelAdmin):
    list_display = ('locality', 'neighbor')
    autocomplete_fields = ('locality', 'neighbor')


@admin.register(Trip)
class TripAdmin(admin.ModelAdmin):
    list_display = ('origin', 'destination', 'departure_at', 'seats_available', 'seats_total', 'status')
    list_filter = ('status',)