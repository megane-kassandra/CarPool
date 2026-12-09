"""Small Python configuration service; secrets are never returned by this API."""

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CONFIG_FILE = Path(os.getenv('CARPOOL_CONFIG_FILE', ROOT / 'backend/config-service/config.json'))


class Handler(BaseHTTPRequestHandler):
    server_version = 'CarPoolConfig/1.0'

    def log_message(self, fmt, *args):
        print(f'[config] {self.address_string()} {fmt % args}', flush=True)

    def _json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == '/health/':
            return self._json(200, {'service': 'config', 'status': 'ok'})
        if self.path != '/api/v1/config/':
            return self._json(404, {'detail': 'Route de configuration introuvable.'})
        expected = os.getenv('INTERNAL_API_KEY', '')
        supplied = self.headers.get('X-Internal-Key', '')
        if not expected or not hmac.compare_digest(expected, supplied):
            return self._json(403, {'detail': 'Accès interne requis.'})
        try:
            data = json.loads(CONFIG_FILE.read_text())
        except (OSError, ValueError):
            return self._json(503, {'detail': 'Configuration centrale illisible.'})
        data.setdefault('gateway', {})['public_url'] = os.getenv(
            'CARPOOL_GATEWAY_URL', data['gateway'].get('public_url', 'http://127.0.0.1:8080'),
        ).rstrip('/')
        return self._json(200, data)


def main():
    host = os.getenv('CONFIG_HOST', '127.0.0.1')
    port = int(os.getenv('CONFIG_PORT', '8501'))
    print(f'Configuration Service à http://{host}:{port}', flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == '__main__':
    main()
