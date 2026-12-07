from django.core.management.base import BaseCommand

from trips.models import Locality, LocalityNeighbor

LOCALITIES = {
    'Centre': ['Yaoundé', 'Mbalmayo', 'Obala', 'Nkoteng', 'Mfou'],
    'Littoral': ['Douala', 'Edéa', 'Nkongsamba'],
    'Ouest': ['Bafoussam', 'Bafang', 'Dschang', 'Mbouda'],
    'Sud-Ouest': ['Buea', 'Limbé', 'Kumba'],
    'Nord-Ouest': ['Bamenda'],
    'Sud': ['Ebolowa', 'Kribi'],
    'Est': ['Bertoua'],
    'Adamaoua': ['Ngaoundéré'],
    'Nord': ['Garoua'],
    'Extrême-Nord': ['Maroua'],
}

NEIGHBORS = [
    ('Yaoundé', 'Mfou'), ('Yaoundé', 'Obala'), ('Yaoundé', 'Mbalmayo'),
    ('Douala', 'Edéa'), ('Buea', 'Limbé'), ('Bafoussam', 'Bafang'), ('Bafoussam', 'Mbouda'),
]


class Command(BaseCommand):
    help = "Ajoute les communes de départ et quelques voisinages (modifiable ensuite dans l'admin)."

    def handle(self, *args, **options):
        for region, names in LOCALITIES.items():
            for name in names:
                Locality.objects.get_or_create(name=name, defaults={'region': region})
        for a, b in NEIGHBORS:
            la, lb = Locality.objects.get(name=a), Locality.objects.get(name=b)
            exists = (LocalityNeighbor.objects.filter(locality=la, neighbor=lb).exists()
                      or LocalityNeighbor.objects.filter(locality=lb, neighbor=la).exists())
            if not exists:
                LocalityNeighbor.objects.create(locality=la, neighbor=lb)
        self.stdout.write(self.style.SUCCESS('Communes et voisinages ajoutés.'))