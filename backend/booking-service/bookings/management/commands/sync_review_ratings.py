from django.core.management.base import BaseCommand

from bookings.models import TripReview
from bookings.user_client import UserServiceUnavailable, record_rating


class Command(BaseCommand):
    help = 'Synchronise vers le User Service les notes en attente.'

    def handle(self, *args, **options):
        synced = 0
        for review in TripReview.objects.filter(rating_synced=False).iterator():
            try:
                record_rating(review.reviewed_user_id, review.id, review.rating)
            except UserServiceUnavailable:
                self.stderr.write(f"User Service indisponible; synchronisation suspendue à {review.id}.")
                break
            TripReview.objects.filter(pk=review.pk, rating_synced=False).update(rating_synced=True)
            synced += 1
        self.stdout.write(f'{synced} note(s) synchronisée(s).')
