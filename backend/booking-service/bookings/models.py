import uuid

from django.db import models
from django.db.models import Q


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING_PAYMENT = 'PENDING_PAYMENT', 'En attente de paiement'
        CONFIRMED = 'CONFIRMED', 'Confirmée'
        CANCELLED = 'CANCELLED', 'Annulée'
        EXPIRED = 'EXPIRED', 'Expirée'
        COMPLETED = 'COMPLETED', 'Terminée'

    ACTIVE_STATUSES = (Status.PENDING_PAYMENT, Status.CONFIRMED)

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Identifiants venant d'autres services : pas de clé étrangère, jamais de lecture de leur base.
    trip_id = models.UUIDField(db_index=True)
    passenger_id = models.UUIDField(db_index=True)
    driver_id = models.UUIDField()

    seats = models.PositiveSmallIntegerField()
    # Prix par place au moment de la réservation : si le conducteur change son prix plus tard,
    # ce que le passager a accepté ne bouge pas.
    price_per_seat = models.PositiveIntegerField()

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_PAYMENT, db_index=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.CheckConstraint(condition=Q(seats__gte=1), name='reservation_seats_gte_1'),
            # Un passager ne peut avoir qu'une réservation active par trajet.
            models.UniqueConstraint(
                fields=['trip_id', 'passenger_id'],
                condition=Q(status__in=['PENDING_PAYMENT', 'CONFIRMED']),
                name='one_active_reservation_per_trip_passenger',
            ),
        ]

    def __str__(self):
        return f'Réservation {self.id} ({self.status})'

    @property
    def total_amount(self):
        return self.seats * self.price_per_seat