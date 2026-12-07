from rest_framework import serializers

from .models import Reservation


class ReservationCreateSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    seats = serializers.IntegerField(min_value=1, max_value=10)


class ReservationSerializer(serializers.ModelSerializer):
    total_amount = serializers.IntegerField(read_only=True)

    class Meta:
        model = Reservation
        fields = ('id', 'trip_id', 'passenger_id', 'driver_id', 'seats', 'price_per_seat',
                  'total_amount', 'status', 'expires_at', 'created_at', 'cancelled_at')
        read_only_fields = fields