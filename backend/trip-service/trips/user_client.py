import requests
from django.conf import settings


def is_verified(user_id):
    try:
        response = requests.get(
            f'{settings.USER_SERVICE_URL}/internal/users/{user_id}/card/',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY}, timeout=5,
        )
    except requests.RequestException as exc:
        raise UserServiceUnavailable() from exc
    if response.status_code == 404:
        return False
    if response.status_code != 200:
        raise UserServiceUnavailable()
    return bool(response.json().get('is_verified'))


class UserServiceUnavailable(Exception):
    pass
