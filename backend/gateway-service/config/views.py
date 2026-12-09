import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse


HOP_BY_HOP = {
    'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
    'te', 'trailers', 'transfer-encoding', 'upgrade', 'content-encoding',
    'content-length',
}


def _internal_get(url, timeout=2):
    request = Request(url, headers={
        'X-Internal-Key': settings.INTERNAL_API_KEY,
        'Accept': 'application/json',
    })
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())


def _config():
    return _internal_get(f'{settings.CONFIG_SERVICE_URL}/api/v1/config/')


def home(request):
    try:
        destination = _config()['gateway'].get('homepage', '/trips/')
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError):
        destination = '/trips/'
    return HttpResponseRedirect(destination)


def health(request):
    results = {'gateway': 'ok'}
    for name, url in (
        ('config', f'{settings.CONFIG_SERVICE_URL}/health/'),
        ('registry', f'{settings.SERVICE_REGISTRY_URL}/health/'),
    ):
        try:
            _internal_get(url)
            results[name] = 'ok'
        except (HTTPError, URLError, TimeoutError, OSError, ValueError):
            results[name] = 'unavailable'
    code = 200 if all(value == 'ok' for value in results.values()) else 503
    return JsonResponse({'status': 'ok' if code == 200 else 'degraded', 'components': results}, status=code)


def proxy(request, prefix, upstream_path=''):
    try:
        config = _config()
        service_name = config['gateway']['routes'].get(prefix)
        if not service_name:
            return JsonResponse({'detail': 'Route inconnue sur la passerelle.'}, status=404)
        instance = _internal_get(
            f'{settings.SERVICE_REGISTRY_URL}/api/v1/services/{service_name}/'
        )
        base_url = instance['base_url'].rstrip('/')
    except HTTPError as exc:
        status = 503 if exc.code == 404 else 502
        return JsonResponse({'detail': 'Service non enregistré ou configuration indisponible.'}, status=status)
    except (URLError, TimeoutError, OSError, ValueError, KeyError):
        return JsonResponse({'detail': 'Registre ou service de configuration indisponible.'}, status=503)

    path = '/' + upstream_path if upstream_path else '/'
    url = base_url + path
    query = request.META.get('QUERY_STRING', '')
    if query:
        url += '?' + query
    headers = {}
    for name, value in request.META.items():
        if name.startswith('HTTP_'):
            header = name[5:].replace('_', '-').title()
            if header.lower() not in HOP_BY_HOP and header.lower() != 'host':
                headers[header] = value
    if request.META.get('CONTENT_TYPE'):
        headers['Content-Type'] = request.META['CONTENT_TYPE']
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', ''))
    headers['X-Forwarded-For'] = forwarded
    headers['X-Forwarded-Proto'] = request.META.get('HTTP_X_FORWARDED_PROTO', request.scheme)
    headers['X-Forwarded-Host'] = request.get_host()
    headers['Host'] = request.get_host()

    try:
        from urllib.request import Request, urlopen
        upstream_request = Request(url, data=request.body if request.method not in ('GET', 'HEAD') else None,
                                   headers=headers, method=request.method)
        try:
            upstream = urlopen(upstream_request, timeout=60)
        except HTTPError as response:
            upstream = response
        body = upstream.read()
        response = HttpResponse(body, status=upstream.status)
        for name, value in upstream.headers.items():
            if name.lower() not in HOP_BY_HOP and name.lower() != 'set-cookie':
                response[name] = value
        for cookie in upstream.headers.get_all('Set-Cookie', []):
            response.cookies.load(cookie)
        location = response.get('Location')
        if location:
            parsed = urlsplit(location)
            if parsed.scheme in ('http', 'https') and parsed.netloc == urlsplit(base_url).netloc:
                response['Location'] = f'/{prefix}{parsed.path}' + (f'?{parsed.query}' if parsed.query else '')
            elif location.startswith('/') and not location.startswith('/static/'):
                response['Location'] = f'/{prefix}{location}'
        return response
    except (URLError, TimeoutError, OSError, ValueError):
        return JsonResponse({'detail': f'Le service {service_name} ne répond pas.'}, status=502)
