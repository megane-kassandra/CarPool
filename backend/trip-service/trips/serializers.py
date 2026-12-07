from django.utils import timezone
from rest_framework import serializers

from .models import Locality, Trip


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