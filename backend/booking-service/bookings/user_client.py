import requests
from django.conf import settings
from shared.platform_client import PlatformUnavailable, service_url


TIMEOUT = 5


class UserServiceUnavailable(Exception):
    pass


def _get(path):
    try:
        response = requests.get(
            f'{service_url("profile", settings.USER_SERVICE_URL)}{path}',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY},
            timeout=TIMEOUT,
        )
    except (requests.RequestException, PlatformUnavailable) as exc:
        raise UserServiceUnavailable() from exc
    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise UserServiceUnavailable()
    return response


def get_card(user_id):
    response = _get(f'/internal/users/{user_id}/card/')
    return response.json() if response else None


def get_photo(user_id):
    return _get(f'/internal/users/{user_id}/photo/')


def record_rating(user_id, review_id, rating):
    try:
        response = requests.post(
            f'{service_url("profile", settings.USER_SERVICE_URL)}/internal/users/{user_id}/ratings/',
            json={'review_id': str(review_id), 'rating': rating},
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=TIMEOUT,
        )
    except (requests.RequestException, PlatformUnavailable) as exc:
        raise UserServiceUnavailable() from exc
    if response.status_code not in (200, 201):
        raise UserServiceUnavailable()


def is_verified(user_id):
    card = get_card(user_id)
    return bool(card and card.get('is_verified'))
