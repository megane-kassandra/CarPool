from django.contrib import admin

from django.utils import timezone

from .models import CompanyDriver, Locality, LocalityNeighbor, RoadReport, Trip, Vehicle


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


class VerificationAdminMixin:
    list_filter = ('status',)
    readonly_fields = ('id', 'created_at')

    def save_model(self, request, obj, form, change):
        if change and 'status' in form.changed_data:
            obj.reviewed_at = timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(Vehicle)
class VehicleAdmin(VerificationAdminMixin, admin.ModelAdmin):
    list_display = ('registration', 'make', 'model_name', 'owner_id', 'capacity', 'status', 'insurance_expires_at')
    search_fields = ('registration', 'make', 'model_name', 'owner_id')
    readonly_fields = VerificationAdminMixin.readonly_fields + ('owner_id',
        'registration_document', 'registration_document_type',
        'insurance_document', 'insurance_document_type', 'reviewed_at',
    )


@admin.register(CompanyDriver)
class CompanyDriverAdmin(VerificationAdminMixin, admin.ModelAdmin):
    list_display = ('full_name', 'company_id', 'license_number', 'status')
    search_fields = ('full_name', 'company_id', 'license_number')
    readonly_fields = VerificationAdminMixin.readonly_fields + (
        'company_id', 'license_document', 'license_document_type', 'photo',
        'photo_content_type', 'reviewed_at',
    )


@admin.register(RoadReport)
class RoadReportAdmin(admin.ModelAdmin):
    list_display = ('category', 'status', 'reporter_id', 'created_at', 'expires_at')
    list_filter = ('category', 'status', 'created_at')
    readonly_fields = ('id', 'reporter_id', 'created_at')
