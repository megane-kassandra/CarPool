import os


def service_urls(request):
    direct = {
        'auth': os.getenv('CARPOOL_AUTH_URL', 'http://127.0.0.1:8000'),
        'trip': os.getenv('CARPOOL_TRIP_URL', 'http://127.0.0.1:8001'),
        'booking': os.getenv('CARPOOL_BOOKING_URL', 'http://127.0.0.1:8002'),
        'messaging': os.getenv('CARPOOL_MESSAGING_URL', 'http://127.0.0.1:8003'),
        'profile': os.getenv('CARPOOL_PROFILE_URL', 'http://127.0.0.1:8004'),
    }
    if os.getenv('CARPOOL_USE_GATEWAY', 'False').lower() != 'true':
        return {'service_urls': direct}

    try:
        from shared.platform_client import PlatformUnavailable, platform_config
        config = platform_config(required=True)
        gateway = os.getenv('CARPOOL_GATEWAY_URL', config['gateway']['public_url']).rstrip('/')
        prefixes = config['gateway']['prefixes']
        return {'service_urls': {
            name: f'{gateway}/{prefixes[name]}'
            for name in ('auth', 'trip', 'booking', 'messaging', 'profile')
        }}
    except (KeyError, TypeError, PlatformUnavailable):
        # Les pages restent consultables en mode direct si la plateforme n'est pas démarrée.
        return {'service_urls': direct}
