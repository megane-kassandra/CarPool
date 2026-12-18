import uuid

from django.core.management.base import BaseCommand

from profiles.models import Profile


DEMO_NAMESPACE = uuid.UUID('749790a9-a754-47be-a234-d256bb996d32')
DEMO_PROFILES = [
    ('driver-0', 'Amina', 'Nana', 'Yaoundé'),
    ('driver-1', 'Patrick', 'Manga', 'Douala'),
    ('driver-2', 'Chantal', 'Fouda', 'Bafoussam'),
    ('driver-3', 'Serge', 'Tchoumi', 'Bamenda'),
    ('passenger-0', 'Mireille', 'Etoa', 'Yaoundé'),
]


class Command(BaseCommand):
    help = 'Ajoute les profils de démonstration associés aux comptes de test.'

    def handle(self, *args, **options):
        for key, first_name, last_name, city in DEMO_PROFILES:
            Profile.objects.update_or_create(
                user_id=uuid.uuid5(DEMO_NAMESPACE, key),
                defaults={
                    'first_name': first_name,
                    'last_name': last_name,
                    'city': city,
                    'verification_status': Profile.VERIF_PENDING,
                },
            )
        self.stdout.write(self.style.SUCCESS(f'{len(DEMO_PROFILES)} profils de test prêts, sans photos fictives.'))
