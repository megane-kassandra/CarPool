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
            'origin_meeting_point', 'destination_meeting_point', 'origin_latitude', 'origin_longitude',
            'destination_latitude', 'destination_longitude',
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
    origin_meeting_point = serializers.CharField(max_length=160, required=False, allow_blank=True, default='')
    destination_meeting_point = serializers.CharField(max_length=160, required=False, allow_blank=True, default='')
    origin_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False, allow_null=True)
    origin_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False, allow_null=True)
    destination_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False, allow_null=True)
    destination_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False, allow_null=True)
    seats_total = serializers.IntegerField(min_value=1, max_value=60)
    price_per_seat = serializers.IntegerField(min_value=0)
    vehicle_id = serializers.UUIDField(required=True)

    class Meta:
        model = Trip
        fields = ('origin', 'destination', 'origin_meeting_point', 'destination_meeting_point',
                  'origin_latitude', 'origin_longitude', 'destination_latitude',
                  'destination_longitude', 'departure_at', 'price_per_seat',
                  'seats_total', 'vehicle_id', 'express_enabled')

    def validate_departure_at(self, value):
        if value <= timezone.now():
            raise serializers.ValidationError("La date de départ doit être dans le futur.")
        return value

    def validate(self, attrs):
        for point in ('origin', 'destination'):
            latitude = attrs.get(f'{point}_latitude')
            longitude = attrs.get(f'{point}_longitude')
            if (latitude is None) != (longitude is None):
                raise serializers.ValidationError({
                    f'{point}_latitude': 'Latitude et longitude doivent être fournies ensemble.'
                })

        # Deux villes identiques sont permises uniquement si le trajet relie deux points distincts.
        if attrs['origin'] == attrs['destination']:
            origin_coords = (attrs.get('origin_latitude'), attrs.get('origin_longitude'))
            destination_coords = (attrs.get('destination_latitude'), attrs.get('destination_longitude'))
            has_distinct_stops = (
                None not in origin_coords
                and None not in destination_coords
                and origin_coords != destination_coords
            )
            if not has_distinct_stops:
                raise serializers.ValidationError({
                    'destination': 'Pour un trajet dans une même ville, choisissez deux points de rendez-vous distincts.'
                })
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
    registration = serializers.CharField(max_length=24, required=False, allow_blank=True, allow_null=True)
    make = serializers.CharField(max_length=80)
    model_name = serializers.CharField(max_length=80, required=False, allow_blank=True, default='')
    capacity = serializers.IntegerField(min_value=1, max_value=60)
    insurance_expires_at = serializers.DateField(required=False, allow_null=True)

    def validate_make(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('La marque est obligatoire.')
        return value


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
