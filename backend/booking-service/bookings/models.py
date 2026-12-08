import uuid
import hashlib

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
    # Le code en clair n'est jamais conservé. Il est communiqué une fois au passager
    # à la confirmation, puis comparé à ce condensat par le conducteur au départ.
    departure_code_digest = models.CharField(max_length=64, blank=True, default='')
    departure_code_used_at = models.DateTimeField(null=True, blank=True)
    is_express = models.BooleanField(default=False)
    pickup_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    pickup_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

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

    @staticmethod
    def digest_departure_code(code):
        return hashlib.sha256(code.encode('utf-8')).hexdigest()


class IncidentReport(models.Model):
    class Category(models.TextChoices):
        PERSON_MISMATCH = 'PERSON_MISMATCH', 'Personne différente'
        VEHICLE_MISMATCH = 'VEHICLE_MISMATCH', 'Véhicule différent'
        SAFETY = 'SAFETY', 'Sécurité'
        OTHER = 'OTHER', 'Autre'

    class Status(models.TextChoices):
        OPEN = 'OPEN', 'À traiter'
        REVIEWING = 'REVIEWING', 'En cours'
        RESOLVED = 'RESOLVED', 'Résolu'
        DISMISSED = 'DISMISSED', 'Classé sans suite'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reservation = models.ForeignKey(Reservation, on_delete=models.PROTECT, related_name='reports')
    reporter_id = models.UUIDField(db_index=True)
    category = models.CharField(max_length=24, choices=Category.choices)
    description = models.CharField(max_length=2000)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    resolution_note = models.CharField(max_length=2000, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Signalement {self.id} ({self.status})'


class TripReview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reservation = models.ForeignKey(Reservation, on_delete=models.PROTECT, related_name='reviews')
    reviewer_id = models.UUIDField(db_index=True)
    reviewed_user_id = models.UUIDField(db_index=True)
    rating = models.PositiveSmallIntegerField()
    comment = models.CharField(max_length=1000, blank=True)
    rating_synced = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(fields=['reservation', 'reviewer_id'], name='one_review_per_reservation_user'),
            models.CheckConstraint(condition=Q(rating__gte=1) & Q(rating__lte=5), name='review_rating_1_to_5'),
        ]


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user_id = models.UUIDField(db_index=True)
    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name='notifications')
    event = models.CharField(max_length=32)
    message = models.CharField(max_length=240)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']


class SOSAlert(models.Model):
    class Status(models.TextChoices):
        OPEN = 'OPEN', 'À traiter'
        ACKNOWLEDGED = 'ACKNOWLEDGED', 'Prise en compte'
        RESOLVED = 'RESOLVED', 'Résolue'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reservation = models.ForeignKey(Reservation, on_delete=models.PROTECT, related_name='sos_alerts')
    reporter_id = models.UUIDField(db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    message = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
