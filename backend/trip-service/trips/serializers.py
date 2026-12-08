from django.utils import timezone
from rest_framework import serializers

from .models import CompanyDriver, Locality, RoadReport, Trip, Vehicle


class LocalitySerializer(serializers.ModelSerializer):
    class Meta:
        model = Locality
        fields = ('id', 'name', 'region')


class TripSerializer(serializers.ModelSerializer):
    """Lecture d'un trajet (ce que l'API renvoie)."""

    origin = LocalitySerializer(read_only=True)
    destination = LocalitySerializer(read_only=True)

    class Meta:
        model = Trip
        fields = (
            'id', 'driver_id', 'publisher_account_type', 'origin', 'destination',
            'departure_at', 'price_per_seat', 'seats_total', 'seats_available',
            'vehicle_id', 'express_enabled', 'status', 'created_at',
            'gps_sharing_enabled',
            'assigned_company_driver_id',
        )
        read_only_fields = fields


class TripCreateSerializer(serializers.ModelSerializer):
    """Écriture : ce que le conducteur envoie pour publier."""

    origin = serializers.PrimaryKeyRelatedField(queryset=Locality.objects.filter(is_active=True))
    destination = serializers.PrimaryKeyRelatedField(queryset=Locality.objects.filter(is_active=True))
    seats_total = serializers.IntegerField(min_value=1, max_value=60)
    price_per_seat = serializers.IntegerField(min_value=0)

    class Meta:
        model = Trip
        fields = ('origin', 'destination', 'departure_at', 'price_per_seat',
                  'seats_total', 'vehicle_id', 'express_enabled')

    def validate_departure_at(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError("La date de départ doit être dans le futur.")
        return value

    def validate(self, attrs):
        if attrs['origin'] == attrs['destination']:
            raise serializers.ValidationError("Le départ et l'arrivée doivent être différents.")
        return attrs

    def create(self, validated_data):
        # Au départ, toutes les places sont libres.
        validated_data['seats_available'] = validated_data['seats_total']
        return super().create(validated_data)
    

class TripUpdateSerializer(serializers.ModelSerializer):
    """Seuls ces champs sont modifiables par le conducteur."""

    seats_total = serializers.IntegerField(min_value=1, max_value=60, required=False)
    price_per_seat = serializers.IntegerField(min_value=0, required=False)

    class Meta:
        model = Trip
        fields = ('departure_at', 'price_per_seat', 'seats_total', 'express_enabled')

    def validate_departure_at(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError("La date de départ doit être dans le futur.")
        return value

    def validate(self, attrs):
        trip = self.instance
        if trip.status != Trip.Status.PUBLISHED:
            raise serializers.ValidationError("Seul un trajet publié peut être modifié.")
        if trip.departure_at <= timezone.now():
            raise serializers.ValidationError("Ce trajet est déjà parti : modification impossible.")
        new_total = attrs.get('seats_total')
        if new_total is not None and new_total < trip.seats_booked:
            raise serializers.ValidationError({
                'seats_total': f"{trip.seats_booked} place(s) déjà réservée(s) : "
                               "on ne peut pas descendre en dessous."
            })
        return attrs

    def update(self, instance, validated_data):
        new_total = validated_data.get('seats_total')
        if new_total is not None:
            # On conserve le nombre de places déjà réservées.
            validated_data['seats_available'] = new_total - instance.seats_booked
        return super().update(instance, validated_data)
    
    
class SeatsSerializer(serializers.Serializer):
    seats = serializers.IntegerField(min_value=1, max_value=60)
    express = serializers.BooleanField(required=False, default=False)


class TripLocationSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    accuracy_m = serializers.IntegerField(min_value=0, max_value=65535, required=False, allow_null=True)


class VehicleInputSerializer(serializers.Serializer):
    registration = serializers.CharField(max_length=24)
    make = serializers.CharField(max_length=80)
    model_name = serializers.CharField(max_length=80)
    capacity = serializers.IntegerField(min_value=1, max_value=60)
    insurance_expires_at = serializers.DateField()
    registration_document = serializers.FileField()
    insurance_document = serializers.FileField()

    def validate(self, attrs):
        for name in ('registration_document', 'insurance_document'):
            uploaded = attrs[name]
            if uploaded.size > 10 * 1024 * 1024:
                raise serializers.ValidationError({name: 'Taille maximale : 10 Mo.'})
            if uploaded.content_type not in ('application/pdf', 'image/jpeg', 'image/png'):
                raise serializers.ValidationError({name: 'Formats acceptés : PDF, JPEG ou PNG.'})
        return attrs


class VehicleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vehicle
        fields = ('id', 'registration', 'make', 'model_name', 'capacity',
                  'insurance_expires_at', 'status', 'review_note', 'created_at')
        read_only_fields = fields


class CompanyDriverInputSerializer(serializers.Serializer):
    full_name = serializers.CharField(max_length=160)
    license_number = serializers.CharField(max_length=80)
    license_document = serializers.FileField()
    photo = serializers.FileField()

    def _validate_file(self, uploaded, image_only=False):
        if uploaded.size > 10 * 1024 * 1024:
            raise serializers.ValidationError('Taille maximale : 10 Mo.')
        types = ('image/jpeg', 'image/png') if image_only else ('application/pdf', 'image/jpeg', 'image/png')
        if uploaded.content_type not in types:
            raise serializers.ValidationError('Formats acceptés : PDF, JPEG ou PNG.' if not image_only else 'Formats acceptés : JPEG ou PNG.')
        return uploaded

    def validate_license_document(self, uploaded):
        return self._validate_file(uploaded)

    def validate_photo(self, uploaded):
        return self._validate_file(uploaded, image_only=True)


class CompanyDriverSerializer(serializers.ModelSerializer):
    class Meta:
        model = CompanyDriver
        fields = ('id', 'full_name', 'license_number', 'status', 'review_note', 'created_at')
        read_only_fields = fields


class CompanyDriverAssignmentSerializer(serializers.Serializer):
    driver_id = serializers.UUIDField()


class RouteRequestSerializer(serializers.Serializer):
    origin_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    origin_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    destination_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    destination_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)


class ExpressPickupSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)


class RoadReportCreateSerializer(serializers.ModelSerializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)

    class Meta:
        model = RoadReport
        fields = ('category', 'latitude', 'longitude', 'description')


class RoadReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = RoadReport
        fields = ('id', 'category', 'latitude', 'longitude', 'description', 'created_at', 'expires_at')
