import uuid

from django.db import models


class Conversation(models.Model):
    """Une conversation entre le conducteur et le passager d'UNE réservation."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Une seule conversation par réservation.
    reservation_id = models.UUIDField(unique=True)
    # Copiés depuis le Booking Service à la création : ce service ne lit jamais sa base.
    trip_id = models.UUIDField()
    passenger_id = models.UUIDField(db_index=True)
    driver_id = models.UUIDField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Conversation {self.id}'

    def has_participant(self, user_id):
        return str(user_id) in (str(self.passenger_id), str(self.driver_id))


class Message(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender_id = models.UUIDField()
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f'{self.sender_id} : {self.body[:30]}'


class EventInbox(models.Model):
    """Idempotent record of domain events consumed from RabbitMQ."""

    event_id = models.UUIDField(primary_key=True)
    event_type = models.CharField(max_length=120, db_index=True)
    source = models.CharField(max_length=80)
    payload = models.JSONField(default=dict)
    occurred_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-received_at']

    def __str__(self):
        return f'{self.event_type} · {self.event_id}'
