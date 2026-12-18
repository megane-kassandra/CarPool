from datetime import timedelta
import uuid

from django.core.management import BaseCommand, call_command
from django.utils import timezone

from trips.models import Locality, Trip, Vehicle


DEMO_NAMESPACE = uuid.UUID('749790a9-a754-47be-a234-d256bb996d32')
DEMO_TRIPS = [
    ('yaounde-douala-morning', 'Yaoundé', 'Douala', 1, 8, 0, 5000, 4, 0, 'Toyota', 'Corolla'),
    ('yaounde-douala-evening', 'Yaoundé', 'Douala', 1, 15, 30, 4500, 3, 1, 'Hyundai', 'Tucson'),
    ('douala-yaounde', 'Douala', 'Yaoundé', 1, 14, 0, 5000, 4, 2, 'Toyota', 'Avensis'),
    ('yaounde-bafoussam', 'Yaoundé', 'Bafoussam', 2, 6, 30, 6500, 3, 3, 'Honda', 'CR-V'),
    ('bafoussam-douala', 'Bafoussam', 'Douala', 2, 9, 0, 3500, 4, 0, 'Toyota', 'Corolla'),
    ('douala-kribi', 'Douala', 'Kribi', 3, 7, 0, 7000, 5, 1, 'Hyundai', 'Tucson'),
    ('yaounde-kribi', 'Yaoundé', 'Kribi', 3, 8, 0, 6500, 3, 2, 'Toyota', 'Avensis'),
    ('douala-bafoussam', 'Douala', 'Bafoussam', 3, 10, 30, 4500, 4, 3, 'Honda', 'CR-V'),
    ('yaounde-bamenda', 'Yaoundé', 'Bamenda', 4, 6, 0, 9000, 4, 0, 'Toyota', 'Corolla'),
    ('bamenda-yaounde', 'Bamenda', 'Yaoundé', 5, 7, 0, 9000, 4, 1, 'Hyundai', 'Tucson'),
]


class Command(BaseCommand):
    help = 'Ajoute des trajets et véhicules fictifs pour la démonstration locale.'

    def handle(self, *args, **options):
        call_command('seed_localities', verbosity=0)
        localities = {item.name: item for item in Locality.objects.filter(
            name__in={row[1] for row in DEMO_TRIPS} | {row[2] for row in DEMO_TRIPS}
        )}
        now = timezone.localtime()
        created_trips = 0
        existing_trips = 0

        for (slug, origin_name, destination_name, days, hour, minute,
             price, capacity, driver_number, make, model_name) in DEMO_TRIPS:
            driver_id = uuid.uuid5(DEMO_NAMESPACE, f'driver-{driver_number}')
            vehicle_id = uuid.uuid5(DEMO_NAMESPACE, f'vehicle-{driver_number}')
            registration = f'DEMO-CP-{driver_number + 1:03d}'
            Vehicle.objects.update_or_create(
                id=vehicle_id,
                defaults={
                    'owner_id': driver_id,
                    'registration': registration,
                    'make': make,
                    'model_name': model_name,
                    'capacity': capacity,
                    'registration_document': b'Demo CarPool local',
                    'registration_document_type': 'text/plain',
                    'insurance_document': b'Demo CarPool local',
                    'insurance_document_type': 'text/plain',
                    'insurance_expires_at': (now + timedelta(days=365)).date(),
                    'status': Vehicle.Status.VERIFIED,
                },
            )

            if slug == 'yaounde-douala-morning':
                departure = now - timedelta(minutes=5)
                trip_status = Trip.Status.IN_PROGRESS
            else:
                departure = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
                departure += timedelta(days=days)
                trip_status = Trip.Status.PUBLISHED
            trip_id = uuid.uuid5(DEMO_NAMESPACE, f'trip-{slug}')
            trip, created = Trip.objects.get_or_create(
                id=trip_id,
                defaults={
                    'driver_id': driver_id,
                    'publisher_account_type': 'INDIVIDUAL',
                    'origin': localities[origin_name],
                    'destination': localities[destination_name],
                    'departure_at': departure,
                    'price_per_seat': price,
                    'seats_total': capacity,
                    'seats_available': capacity,
                    'vehicle_id': vehicle_id,
                    'express_enabled': slug in {'yaounde-douala-evening', 'douala-bafoussam'},
                    'status': trip_status,
                },
            )
            if not created and trip.status != Trip.Status.CANCELLED:
                trip.departure_at = departure
                trip.status = trip_status
                trip.save(update_fields=['departure_at', 'status', 'updated_at'])
            created_trips += int(created)
            existing_trips += int(not created)

        self.stdout.write(self.style.SUCCESS(
            f'{created_trips} trajet(s) de démonstration ajouté(s); '
            f'{existing_trips} déjà présent(s). Ces données sont fictives.'
        ))
