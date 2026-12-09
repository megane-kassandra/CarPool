import requests
from django.conf import settings
from shared.platform_client import PlatformUnavailable, service_url


def _booking_url():
    return service_url('booking', settings.BOOKING_SERVICE_URL)


def complete_trip(trip_id):
    try:
        response = requests.post(
            f'{_booking_url()}/internal/trips/{trip_id}/complete/',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=5,
        )
    except (requests.RequestException, PlatformUnavailable) as exc:
        raise BookingServiceUnavailable() from exc
    if response.status_code != 200:
        raise BookingServiceUnavailable()


def can_view_tracking(trip_id, user_id):
    try:
        response = requests.get(
            f'{_booking_url()}/internal/trips/{trip_id}/participants/{user_id}/tracking-access/',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=5,
        )
    except (requests.RequestException, PlatformUnavailable) as exc:
        raise BookingServiceUnavailable() from exc
    if response.status_code == 200:
        return True
    if response.status_code == 404:
        return False
    raise BookingServiceUnavailable()


def notify_driver_change(trip_id, driver_name):
    try:
        response = requests.post(
            f'{_booking_url()}/internal/trips/{trip_id}/driver-changed/',
            json={'driver_name': driver_name},
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=5,
        )
    except (requests.RequestException, PlatformUnavailable) as exc:
        raise BookingServiceUnavailable() from exc
    if response.status_code != 200:
        raise BookingServiceUnavailable()


def cancel_trip(trip_id):
    try:
        response = requests.post(
            f'{_booking_url()}/internal/trips/{trip_id}/cancelled/',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=5,
        )
    except (requests.RequestException, PlatformUnavailable) as exc:
        raise BookingServiceUnavailable() from exc
    if response.status_code != 200:
        raise BookingServiceUnavailable()


class BookingServiceUnavailable(Exception):
    pass
