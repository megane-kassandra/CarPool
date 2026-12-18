import uuid

from django.core.management.base import BaseCommand

from bookings.models import Reservation


DEMO_NAMESPACE = uuid.UUID('749790a9-a754-47be-a234-d256bb996d32')


class Command(BaseCommand):
    help = 'Crée une réservation confirmée pour tester le suivi GPS sur carte.'

    def handle(self, *args, **options):
        trip_id = uuid.uuid5(DEMO_NAMESPACE, 'trip-yaounde-douala-morning')
        driver_id = uuid.uuid5(DEMO_NAMESPACE, 'driver-0')
        passenger_id = uuid.uuid5(DEMO_NAMESPACE, 'passenger-0')
        reservation_id = uuid.uuid5(DEMO_NAMESPACE, 'reservation-live-demo')
        reservation, _ = Reservation.objects.update_or_create(
            id=reservation_id,
            defaults={
                'trip_id': trip_id,
                'passenger_id': passenger_id,
                'driver_id': driver_id,
                'seats': 1,
                'price_per_seat': 5000,
                'status': Reservation.Status.CONFIRMED,
                'departure_code_digest': Reservation.digest_departure_code('123456'),
            },
        )
        self.stdout.write(self.style.SUCCESS(
            f'Réservation GPS prête: {reservation.id}. Ouvrez /reservations/{reservation.id}/confirmed/ avec le compte passager.'
        ))
