from rest_framework import serializers

from .models import IncidentReport, Notification, Reservation, SOSAlert, TripReview


class ReservationCreateSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    seats = serializers.IntegerField(min_value=1, max_value=10)
    pickup_latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False)
    pickup_longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False)

    def validate(self, attrs):
        if (attrs.get('pickup_latitude') is None) != (attrs.get('pickup_longitude') is None):
            raise serializers.ValidationError('Latitude et longitude de prise en charge doivent être fournies ensemble.')
        return attrs


class ReservationSerializer(serializers.ModelSerializer):
    total_amount = serializers.IntegerField(read_only=True)

    class Meta:
        model = Reservation
        fields = ('id', 'trip_id', 'passenger_id', 'driver_id', 'seats', 'price_per_seat',
                  'total_amount', 'status', 'expires_at', 'is_express', 'pickup_latitude',
                  'pickup_longitude', 'created_at', 'cancelled_at')
        read_only_fields = fields


class IncidentReportCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = IncidentReport
        fields = ('reservation', 'category', 'description')

    def validate_description(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('La description est obligatoire.')
        return value


class IncidentReportSerializer(serializers.ModelSerializer):
    reservation_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = IncidentReport
        fields = ('id', 'reservation_id', 'category', 'description', 'status',
                  'resolution_note', 'created_at', 'updated_at')
        read_only_fields = fields


class TripReviewCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = TripReview
        fields = ('rating', 'comment')

    def validate_rating(self, value):
        if not 1 <= value <= 5:
            raise serializers.ValidationError('La note doit être comprise entre 1 et 5.')
        return value


class TripReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = TripReview
        fields = ('id', 'reservation_id', 'reviewer_id', 'reviewed_user_id',
                  'rating', 'comment', 'rating_synced', 'created_at')
        read_only_fields = fields


class NotificationSerializer(serializers.ModelSerializer):
    reservation_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Notification
        fields = ('id', 'reservation_id', 'event', 'message', 'created_at', 'read_at')
        read_only_fields = fields


class SOSCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = SOSAlert
        fields = ('latitude', 'longitude', 'message')

    def validate(self, attrs):
        if (attrs.get('latitude') is None) != (attrs.get('longitude') is None):
            raise serializers.ValidationError('Latitude et longitude doivent être fournies ensemble.')
        return attrs


class SOSAlertSerializer(serializers.ModelSerializer):
    reservation_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = SOSAlert
        fields = ('id', 'reservation_id', 'reporter_id', 'latitude', 'longitude',
                  'message', 'status', 'created_at', 'updated_at')
        read_only_fields = fields
