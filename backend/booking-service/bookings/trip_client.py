import requests
from django.conf import settings
from shared.platform_client import PlatformUnavailable, service_url

TIMEOUT = 5  # secondes : on n'attend pas indéfiniment un service qui ne répond pas


class TripNotFound(Exception):
    pass


class NotEnoughSeats(Exception):
    pass


class TripServiceUnavailable(Exception):
    pass


def _url(path):
    return f'{service_url("trip", settings.TRIP_SERVICE_URL)}{path}'


def _headers():
    return {'X-Internal-Key': settings.INTERNAL_API_KEY}


def get_trip(trip_id):
    """Infos publiques d'un trajet (conducteur, statut...)."""
    try:
        r = requests.get(_url(f'/api/v1/trips/{trip_id}/'), timeout=TIMEOUT)
    except (requests.RequestException, PlatformUnavailable):
        raise TripServiceUnavailable()
    if r.status_code == 404:
        raise TripNotFound()
    if r.status_code != 200:
        raise TripServiceUnavailable()
    return r.json()


def reserve_seats(trip_id, seats, express=False):
    """Retire des places (opération atomique côté Trip Service)."""
    try:
        r = requests.post(_url(f'/internal/trips/{trip_id}/reserve/'),
                          json={'seats': seats, 'express': express}, headers=_headers(), timeout=TIMEOUT)
    except (requests.RequestException, PlatformUnavailable):
        raise TripServiceUnavailable()
    if r.status_code == 200:
        return r.json()
    if r.status_code == 409:
        raise NotEnoughSeats()
    if r.status_code == 404:
        raise TripNotFound()
    raise TripServiceUnavailable()


def release_seats(trip_id, seats):
    """Rend des places au trajet."""
    try:
        r = requests.post(_url(f'/internal/trips/{trip_id}/release/'),
                          json={'seats': seats}, headers=_headers(), timeout=TIMEOUT)
    except (requests.RequestException, PlatformUnavailable):
        raise TripServiceUnavailable()
    if r.status_code != 200:
        raise TripServiceUnavailable()
    return r.json()


def get_assigned_driver_card(trip_id, photo=False):
    params = {'photo': '1'} if photo else None
    try:
        r = requests.get(
            _url(f'/internal/trips/{trip_id}/assigned-driver-card/'),
            params=params, headers=_headers(), timeout=TIMEOUT,
        )
    except (requests.RequestException, PlatformUnavailable):
        raise TripServiceUnavailable()
    if r.status_code == 404:
        raise TripNotFound()
    if r.status_code != 200:
        raise TripServiceUnavailable()
    return r if photo else r.json()


def express_pickup_compatible(trip_id, latitude, longitude):
    try:
        r = requests.post(
            _url(f'/internal/trips/{trip_id}/express-pickup-check/'),
            json={'latitude': str(latitude), 'longitude': str(longitude)},
            headers=_headers(), timeout=TIMEOUT,
        )
    except (requests.RequestException, PlatformUnavailable):
        raise TripServiceUnavailable()
    if r.status_code == 200:
        return True
    if r.status_code == 409:
        return False
    raise TripServiceUnavailable()
