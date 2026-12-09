"""Clients standards pour le service de configuration et le registre interne."""

import json
import os
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


CONFIG_URL = os.getenv('CONFIG_SERVICE_URL', 'http://127.0.0.1:8501').rstrip('/')
REGISTRY_URL = os.getenv('SERVICE_REGISTRY_URL', 'http://127.0.0.1:8500').rstrip('/')
_cache_lock = threading.Lock()
_config_cache = None
_config_expiry = 0.0


class PlatformUnavailable(Exception):
    pass


def _get_json(url, timeout=1.5):
    request = Request(url, headers={'X-Internal-Key': os.getenv('INTERNAL_API_KEY', ''),
                                    'Accept': 'application/json'})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def platform_config(required=False):
    global _config_cache, _config_expiry
    with _cache_lock:
        if _config_cache is not None and time.monotonic() < _config_expiry:
            return _config_cache
    try:
        config = _get_json(f'{CONFIG_URL}/api/v1/config/')
    except (HTTPError, URLError, TimeoutError, OSError, ValueError) as exc:
        if required:
            raise PlatformUnavailable('Configuration Service indisponible.') from exc
        return None
    with _cache_lock:
        _config_cache = config
        _config_expiry = time.monotonic() + 10
    return config


def service_url(name, fallback=None):
    """Résout une instance via le registre, avec fallback local en mode standalone."""
    discovery_enabled = os.getenv('SERVICE_DISCOVERY_ENABLED', 'False').lower() == 'true'
    if not discovery_enabled:
        if fallback:
            return fallback.rstrip('/')
        raise PlatformUnavailable(f'Découverte de services désactivée pour {name}.')
    try:
        item = _get_json(f'{REGISTRY_URL}/api/v1/services/{name}/')
        return item['base_url'].rstrip('/')
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
        if os.getenv('SERVICE_DISCOVERY_REQUIRED', 'False').lower() == 'true':
            raise PlatformUnavailable(f'Aucune instance active enregistrée pour {name}.') from exc
        if fallback:
            return fallback.rstrip('/')
        raise PlatformUnavailable(f'Service {name} introuvable.') from exc
