from django.db import models


class Profile(models.Model):
    # Même identifiant que dans l'Auth Service : c'est le lien entre les deux, sans clé étrangère.
    user_id = models.UUIDField(primary_key=True)
    account_type = models.CharField(max_length=20, default='INDIVIDUAL')

    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=100, blank=True)
    bio = models.CharField(max_length=500, blank=True)

    # Note stockée en somme + nombre d'avis : la moyenne se calcule, et le Review Service
    # pourra mettre à jour ces deux compteurs de façon atomique.
    rating_sum = models.PositiveIntegerField(default=0)
    rating_count = models.PositiveIntegerField(default=0)

    # Photo de profil : stockée en base, jamais servie par une adresse publique.
    photo = models.BinaryField(null=True, blank=True, editable=True)
    photo_content_type = models.CharField(max_length=50, blank=True)
    photo_updated_at = models.DateTimeField(null=True, blank=True)
    identity_document = models.BinaryField(null=True, blank=True, editable=True)
    identity_document_content_type = models.CharField(max_length=50, blank=True)
    identity_document_updated_at = models.DateTimeField(null=True, blank=True)

    # Connexion par visage : facultative, avec un consentement distinct.
    face_login_enabled = models.BooleanField(default=False)
    face_consent_at = models.DateTimeField(null=True, blank=True)

    # Vérification de la photo par la CNI (passager) ou le permis (conducteur).
    VERIF_PENDING = 'PENDING'
    VERIF_VERIFIED = 'VERIFIED'
    VERIF_REVIEW = 'REVIEW'      # doute : examen manuel par l'administrateur
    VERIF_REJECTED = 'REJECTED'
    VERIFICATION_CHOICES = [
        (VERIF_PENDING, 'En attente'),
        (VERIF_VERIFIED, 'Vérifié'),
        (VERIF_REVIEW, 'À examiner'),
        (VERIF_REJECTED, 'Refusé'),
    ]
    verification_status = models.CharField(
        max_length=10, choices=VERIFICATION_CHOICES, default=VERIF_PENDING
    )
    verification_score = models.FloatField(null=True, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.display_name

    @property
    def display_name(self):
        name = f'{self.first_name} {self.last_name}'.strip()
        return name or 'Utilisateur CarPool'

    @property
    def rating_average(self):
        if not self.rating_count:
            return None
        return round(self.rating_sum / self.rating_count, 2)

    @property
    def is_verified(self):
        return self.verification_status == self.VERIF_VERIFIED


class FaceAttempt(models.Model):
    """Journal des connexions par visage : jamais l'image, seulement le résultat."""
    user_id = models.UUIDField(db_index=True)
    success = models.BooleanField()
    similarity = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class RatingEvent(models.Model):
    """Événement idempotent provenant du Booking Service."""
    review_id = models.UUIDField(primary_key=True)
    user_id = models.UUIDField(db_index=True)
    rating = models.PositiveSmallIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
