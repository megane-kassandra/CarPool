from django.core.management.base import BaseCommand
from django.utils import timezone

from bookings.models import Reservation
from bookings.services import close_reservation
from bookings.trip_client import TripServiceUnavailable


class Command(BaseCommand):
    help = "Expire les réservations non payées dont le délai est dépassé et rend les places."

    def handle(self, *args, **options):
        overdue = Reservation.objects.filter(
            status=Reservation.Status.PENDING_PAYMENT, expires_at__lte=timezone.now())
        expired = 0
        for r in overdue:
            try:
                if close_reservation(r.pk, [Reservation.Status.PENDING_PAYMENT], Reservation.Status.EXPIRED):
                    expired += 1
            except TripServiceUnavailable:
                self.stderr.write(f'Trip Service injoignable, réservation {r.pk} réessayée au prochain passage.')
        self.stdout.write(self.style.SUCCESS(f'{expired} réservation(s) expirée(s).'))