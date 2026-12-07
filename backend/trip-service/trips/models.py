import uuid

from django.db import models
from django.db.models import F, Q


class Locality(models.Model):
    """Commune / ville desservie. Gérée par l'administrateur."""

    name = models.CharField(max_length=100, unique=True)
    region = models.CharField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'localities'

    def __str__(self):
        return self.name

    def neighbor_ids(self):
        """Ids des communes voisines. La relation est symétrique : on la lit dans les deux sens."""
        pairs = LocalityNeighbor.objects.filter(Q(locality=self) | Q(neighbor=self))
        ids = set()
        for p in pairs:
            ids.add(p.neighbor_id if p.locality_id == self.id else p.locality_id)
        ids.discard(self.id)
        return ids


class LocalityNeighbor(models.Model):
    """Deux communes voisines (A-B vaut aussi B-A)."""

    locality = models.ForeignKey(Locality, on_delete=models.CASCADE, related_name='+')
    neighbor = models.ForeignKey(Locality, on_delete=models.CASCADE, related_name='+')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['locality', 'neighbor'], name='uniq_locality_neighbor'),
            models.CheckConstraint(condition=~Q(locality=F('neighbor')), name='locality_not_own_neighbor'),
        ]

    def __str__(self):
        return f'{self.locality} - {self.neighbor}'


class Trip(models.Model):
    class Status(models.TextChoices):
        PUBLISHED = 'PUBLISHED', 'Publié'
        IN_PROGRESS = 'IN_PROGRESS', 'En cours'
        COMPLETED = 'COMPLETED', 'Terminé'
        CANCELLED = 'CANCELLED', 'Annulé'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # Identifiant du conducteur = user_id du jeton. Pas de clé étrangère : l'utilisateur
    # vit dans l'Auth Service, ce service ne lit jamais sa base.
    driver_id = models.UUIDField(db_index=True)
    publisher_account_type = models.CharField(max_length=20, default='INDIVIDUAL')

    origin = models.ForeignKey(Locality, on_delete=models.PROTECT, related_name='departures')
    destination = models.ForeignKey(Locality, on_delete=models.PROTECT, related_name='arrivals')
    departure_at = models.DateTimeField(db_index=True)

    price_per_seat = models.PositiveIntegerField(help_text='Prix par place en FCFA')
    seats_total = models.PositiveSmallIntegerField()
    # Compteur tenu par CE service, modifié uniquement par mise à jour atomique.
    seats_available = models.PositiveSmallIntegerField()

    vehicle_id = models.UUIDField(null=True, blank=True)  # Vehicle Service, plus tard
    express_enabled = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PUBLISHED, db_index=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['departure_at']
        constraints = [
            models.CheckConstraint(condition=Q(seats_total__gte=1), name='trip_seats_total_gte_1'),
            models.CheckConstraint(
                condition=Q(seats_available__gte=0) & Q(seats_available__lte=F('seats_total')),
                name='trip_seats_available_in_range',
            ),
            models.CheckConstraint(condition=~Q(origin=F('destination')), name='trip_origin_ne_destination'),
        ]

    def __str__(self):
        return f'{self.origin} -> {self.destination} ({self.departure_at:%d/%m/%Y %H:%M})'

    @property
    def seats_booked(self):
        return self.seats_total - self.seats_available