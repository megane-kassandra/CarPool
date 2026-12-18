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
    # Les points de rendez-vous et coordonnées permettent aussi les trajets intra-urbains.
    origin_meeting_point = models.CharField(max_length=160, blank=True, default='')
    destination_meeting_point = models.CharField(max_length=160, blank=True, default='')
    origin_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    origin_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    destination_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    destination_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    departure_at = models.DateTimeField(db_index=True)

    price_per_seat = models.PositiveIntegerField(help_text='Prix par place en FCFA')
    seats_total = models.PositiveSmallIntegerField()
    # Compteur tenu par CE service, modifié uniquement par mise à jour atomique.
    seats_available = models.PositiveSmallIntegerField()

    vehicle_id = models.UUIDField(null=True, blank=True)  # Vehicle Service, plus tard
    assigned_company_driver_id = models.UUIDField(null=True, blank=True)
    express_enabled = models.BooleanField(default=False)
    gps_sharing_enabled = models.BooleanField(default=False)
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
        ]

    def __str__(self):
        return f'{self.origin} -> {self.destination} ({self.departure_at:%d/%m/%Y %H:%M})'

    @property
    def seats_booked(self):
        return self.seats_total - self.seats_available


class TripLocation(models.Model):
    """Dernière position uniquement; aucune trace de déplacement n'est conservée."""
    trip = models.OneToOneField(Trip, on_delete=models.CASCADE, related_name='live_location')
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    accuracy_m = models.PositiveSmallIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class VerifiedAsset(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'En attente'
        VERIFIED = 'VERIFIED', 'Vérifié'
        REJECTED = 'REJECTED', 'Refusé'

    class Meta:
        abstract = True


class Vehicle(VerifiedAsset):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner_id = models.UUIDField(db_index=True)
    registration = models.CharField(max_length=24, unique=True, null=True, blank=True)
    make = models.CharField(max_length=80)
    model_name = models.CharField(max_length=80, blank=True, default='')
    capacity = models.PositiveSmallIntegerField()
    registration_document = models.BinaryField(null=True, blank=True)
    registration_document_type = models.CharField(max_length=100, blank=True, default='')
    insurance_document = models.BinaryField(null=True, blank=True)
    insurance_document_type = models.CharField(max_length=100, blank=True, default='')
    insurance_expires_at = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=VerifiedAsset.Status.choices,
                              default=VerifiedAsset.Status.PENDING, db_index=True)
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        details = f'{self.make} {self.model_name}'.strip()
        return f'{self.registration or "Sans immatriculation"} — {details}'


class CompanyDriver(VerifiedAsset):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    company_id = models.UUIDField(db_index=True)
    full_name = models.CharField(max_length=160)
    license_number = models.CharField(max_length=80)
    license_document = models.BinaryField()
    license_document_type = models.CharField(max_length=100)
    photo = models.BinaryField()
    photo_content_type = models.CharField(max_length=50)
    status = models.CharField(max_length=10, choices=VerifiedAsset.Status.choices,
                              default=VerifiedAsset.Status.PENDING, db_index=True)
    review_note = models.CharField(max_length=500, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['company_id', 'license_number'], name='uniq_company_license')]

    def __str__(self):
        return self.full_name


class RoadReport(models.Model):
    class Category(models.TextChoices):
        TRAFFIC = 'TRAFFIC', 'Embouteillage'
        OBSTACLE = 'OBSTACLE', 'Obstacle'
        ROADWORK = 'ROADWORK', 'Travaux'
        DEGRADED = 'DEGRADED', 'Route dégradée'
        CLOSED = 'CLOSED', 'Route impraticable'

    class Status(models.TextChoices):
        PENDING = 'PENDING', 'À modérer'
        PUBLISHED = 'PUBLISHED', 'Publié'
        REJECTED = 'REJECTED', 'Refusé'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter_id = models.UUIDField(db_index=True)
    category = models.CharField(max_length=12, choices=Category.choices, db_index=True)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    description = models.CharField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ['-created_at']
