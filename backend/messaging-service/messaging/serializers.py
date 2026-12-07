from rest_framework import serializers

from .models import Conversation, Message


class ConversationCreateSerializer(serializers.Serializer):
    reservation_id = serializers.UUIDField()


class ConversationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Conversation
        fields = ('id', 'reservation_id', 'trip_id', 'passenger_id', 'driver_id', 'created_at')
        read_only_fields = fields


class MessageCreateSerializer(serializers.Serializer):
    # trim_whitespace (par défaut) + allow_blank=False : un message de seuls espaces est refusé
    body = serializers.CharField(max_length=2000)


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ('id', 'conversation', 'sender_id', 'body', 'created_at')
        read_only_fields = fields