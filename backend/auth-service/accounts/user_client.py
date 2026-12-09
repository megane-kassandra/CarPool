import requests
from django.conf import settings
from shared.platform_client import PlatformUnavailable, service_url

TIMEOUT = 15  # la comparaison de visages peut prendre quelques secondes


class UserServiceUnavailable(Exception):
    pass


def verify_face(user_id, capture):
    """Demande au User Service si la capture correspond à la photo 4x4 du compte.

    Renvoie {'match': bool, 'reason': str}. Le score n'est jamais renvoyé.
    """
    capture.seek(0)
    try:
        r = requests.post(
            f'{service_url("profile", settings.USER_SERVICE_URL)}/internal/users/{user_id}/face-verify/',
            headers={'X-Internal-Key': settings.INTERNAL_API_KEY},
            files={'capture': (capture.name, capture.read(), capture.content_type)},
            timeout=TIMEOUT,
        )
    except (requests.RequestException, PlatformUnavailable):
        raise UserServiceUnavailable()
    if r.status_code != 200:
        raise UserServiceUnavailable()
    return r.json()
