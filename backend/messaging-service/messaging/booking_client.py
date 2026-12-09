import requests
from django.conf import settings
from shared.platform_client import PlatformUnavailable, service_url

TIMEOUT = 5


class ReservationNotFound(Exception):
    pass


class BookingServiceUnavailable(Exception):
    pass


def get_reservation(reservation_id):
    """Demande au Booking Service qui participe à cette réservation."""
    try:
        r = requests.get(
            f'{service_url("booking", settings.BOOKING_SERVICE_URL)}/internal/reservations/{reservation_id}/',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=TIMEOUT)
    except (requests.RequestException, PlatformUnavailable):
        raise BookingServiceUnavailable()
    if r.status_code == 404:
        raise ReservationNotFound()
    if r.status_code != 200:
        raise BookingServiceUnavailable()
    return r.json()
