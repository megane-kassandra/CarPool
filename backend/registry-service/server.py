"""In-memory service registry with authenticated registration and expiring leases."""

import hmac
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote


LEASE_SECONDS = int(os.getenv('REGISTRY_LEASE_SECONDS', '60'))
ALLOWED_SERVICES = {'auth', 'trip', 'booking', 'messaging', 'profile', 'gateway'}
instances = {}
lock = threading.Lock()


class Handler(BaseHTTPRequestHandler):
    server_version = 'CarPoolRegistry/1.0'

    def log_message(self, fmt, *args):
        print(f'[registry] {self.address_string()} {fmt % args}', flush=True)

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _authorized(self):
        expected = os.getenv('INTERNAL_API_KEY', '')
        supplied = self.headers.get('X-Internal-Key', '')
        return bool(expected) and hmac.compare_digest(expected, supplied)

    def _body(self):
        length = min(int(self.headers.get('Content-Length', '0')), 16384)
        return json.loads(self.rfile.read(length) or b'{}')

    def do_GET(self):
        if self.path == '/health/':
            return self._json(200, {'service': 'registry', 'status': 'ok'})
        match = re.fullmatch(r'/api/v1/services/([a-z-]+)/?', self.path)
        if not match:
            return self._json(404, {'detail': 'Service introuvable dans le registre.'})
        if not self._authorized():
            return self._json(403, {'detail': 'Accès interne requis.'})
        service = match.group(1)
        now = time.time()
        with lock:
            live = [dict(item) for item in instances.values()
                    if item['service'] == service and now - item['last_seen'] <= LEASE_SECONDS]
        if not live:
            return self._json(404, {'detail': f'Aucune instance active pour {service}.'})
        live.sort(key=lambda item: (item['last_seen'], item['instance_id']), reverse=True)
        result = live[0]
        result.pop('last_seen', None)
        return self._json(200, result)

    def do_POST(self):
        if self.path != '/api/v1/instances/':
            return self._json(404, {'detail': 'Route de registre introuvable.'})
        if not self._authorized():
            return self._json(403, {'detail': 'Accès interne requis.'})
        try:
            data = self._body()
            service = str(data['service'])
            instance_id = str(data['instance_id'])[:100]
            base_url = str(data['base_url']).rstrip('/')
            if service not in ALLOWED_SERVICES or not instance_id or not re.fullmatch(r'https?://[^/]+(?::\d+)?', base_url):
                raise ValueError
        except (KeyError, ValueError, TypeError, json.JSONDecodeError):
            return self._json(400, {'detail': 'Enregistrement invalide.'})
        item = {'service': service, 'instance_id': instance_id, 'base_url': base_url,
                'last_seen': time.time()}
        with lock:
            instances[(service, instance_id)] = item
        return self._json(201, {'service': service, 'instance_id': instance_id,
                                'lease_seconds': LEASE_SECONDS})

    def _instance_action(self, delete=False):
        match = re.fullmatch(r'/api/v1/instances/([a-z-]+)/([^/]+)(?:/heartbeat/)?', self.path)
        if not match:
            return self._json(404, {'detail': 'Instance introuvable.'})
        if not self._authorized():
            return self._json(403, {'detail': 'Accès interne requis.'})
        service, instance_id = match.group(1), unquote(match.group(2))
        with lock:
            key = (service, instance_id)
            item = instances.get(key)
            if item and delete:
                del instances[key]
            elif item:
                item['last_seen'] = time.time()
        if item is None:
            return self._json(404, {'detail': 'Instance expirée ou inconnue.'})
        return self._json(200, {'service': service, 'instance_id': instance_id,
                                'status': 'removed' if delete else 'renewed'})

    def do_PUT(self):
        return self._instance_action()

    def do_DELETE(self):
        return self._instance_action(delete=True)


def main():
    host = os.getenv('REGISTRY_HOST', '127.0.0.1')
    port = int(os.getenv('REGISTRY_PORT', '8500'))
    print(f'Service Registry à http://{host}:{port} (lease {LEASE_SECONDS}s)', flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == '__main__':
    main()
