from django.db import transaction
from django.utils import timezone

from . import trip_client
from .models import Reservation


def close_reservation(reservation_id, allowed_from, new_status):
    """Passe une réservation à CANCELLED ou EXPIRED et rend ses places au trajet.

    Renvoie True si la réservation a été fermée, False si elle n'était plus dans un
    état permis (par exemple déjà annulée). Si le Trip Service ne répond pas, une exception
    est levée et RIEN n'est modifié : le statut ne change pas tant que les places
    n'ont pas été rendues.
    """
    with transaction.atomic():
        now = timezone.now()
        # Un seul UPDATE conditionnel : si deux demandes arrivent en même temps, une seule gagne.
        updated = Reservation.objects.filter(
            pk=reservation_id, status__in=allowed_from
        ).update(status=new_status, cancelled_at=now, updated_at=now)
        if not updated:
            return False
        reservation = Reservation.objects.get(pk=reservation_id)
        trip_client.release_seats(reservation.trip_id, reservation.seats)
    return True