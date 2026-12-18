import uuid

from django.core.management.base import BaseCommand

from accounts.models import AuthUser


DEMO_NAMESPACE = uuid.UUID('749790a9-a754-47be-a234-d256bb996d32')
DEMO_PASSWORD = 'CarPool-Test-2026!'
DEMO_USERS = [
    ('driver-0', '+237699987401'),
    ('driver-1', '+237699987402'),
    ('driver-2', '+237699987403'),
    ('driver-3', '+237699987404'),
    ('passenger-0', '+237699987405'),
]


class Command(BaseCommand):
    help = 'Crée les comptes locaux vérifiés utilisés par les trajets de démonstration.'

    def handle(self, *args, **options):
        for key, phone_number in DEMO_USERS:
            user_id = uuid.uuid5(DEMO_NAMESPACE, key)
            user, _ = AuthUser.objects.update_or_create(
                id=user_id,
                defaults={
                    'phone_number': phone_number,
                    'account_type': AuthUser.AccountType.INDIVIDUAL,
                    'individual_role': (
                        AuthUser.IndividualRole.DRIVER if key.startswith('driver-')
                        else AuthUser.IndividualRole.PASSENGER
                    ),
                    'phone_verified': True,
                    'is_active': True,
                },
            )
            user.set_password(DEMO_PASSWORD)
            user.save(update_fields=['password'])
        self.stdout.write(self.style.SUCCESS(
            f'{len(DEMO_USERS)} comptes de test prêts; numéros confirmés, mot de passe commun dans le README.'
        ))
