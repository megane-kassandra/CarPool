#!/usr/bin/env python3
"""Start the local CarPool platform stack after PostgreSQL/RabbitMQ are ready."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
SERVICES = [
    ('auth', 'backend/auth-service', 8000),
    ('trip', 'backend/trip-service', 8001),
    ('booking', 'backend/booking-service', 8002),
    ('messaging', 'backend/messaging-service', 8003),
    ('profile', 'backend/user-service', 8004),
]
processes = []
registered = []


def load_env_file():
    env = os.environ.copy()
    path = ROOT / '.env'
    if not path.exists():
        raise RuntimeError('Fichier .env absent. Copiez .env.example vers .env et renseignez les secrets.')
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        env.setdefault(key, value)
    config_host = env.get('CONFIG_HOST', '127.0.0.1')
    config_port = env.get('CONFIG_PORT', '8501')
    registry_host = env.get('REGISTRY_HOST', '127.0.0.1')
    registry_port = env.get('REGISTRY_PORT', '8500')
    gateway_host = env.get('GATEWAY_HOST', '127.0.0.1')
    gateway_port = env.get('GATEWAY_PORT', '8080')
    env.update({
        'PYTHONUNBUFFERED': '1',
        'CONFIG_SERVICE_URL': os.getenv('CONFIG_SERVICE_URL', env.get('CONFIG_SERVICE_URL', f'http://{config_host}:{config_port}')),
        'SERVICE_REGISTRY_URL': os.getenv('SERVICE_REGISTRY_URL', env.get('SERVICE_REGISTRY_URL', f'http://{registry_host}:{registry_port}')),
        'CARPOOL_GATEWAY_URL': os.getenv('CARPOOL_GATEWAY_URL', env.get('CARPOOL_GATEWAY_URL', f'http://{gateway_host}:{gateway_port}')),
        'CARPOOL_USE_GATEWAY': 'True',
        'SERVICE_DISCOVERY_ENABLED': 'True',
        'SERVICE_DISCOVERY_REQUIRED': 'True',
    })
    if not env.get('RABBITMQ_URL'):
        username = env.get('RABBITMQ_DEFAULT_USER', 'carpool_dev')
        password = env.get('RABBITMQ_DEFAULT_PASS', 'carpool_dev')
        env['RABBITMQ_URL'] = f'amqp://{username}:{password}@127.0.0.1:5672/%2F'
    return env


def request_json(url, key, method='GET', payload=None, timeout=3):
    data = None if payload is None else json.dumps(payload).encode()
    headers = {'Accept': 'application/json', 'X-Internal-Key': key}
    if data is not None:
        headers['Content-Type'] = 'application/json'
    request = Request(url, data=data, headers=headers, method=method)
    with urlopen(request, timeout=timeout) as response:
        body = response.read()
        return json.loads(body) if body else {}


def wait_http(url, process, label, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'{label} s’est arrêté avant de démarrer (code {process.returncode}).')
        try:
            with urlopen(url, timeout=1.5) as response:
                if response.status < 500:
                    return
        except (HTTPError, URLError, TimeoutError, OSError):
            pass
        time.sleep(0.5)
    raise RuntimeError(f'{label} ne répond pas sur {url}.')


def spawn(command, cwd, env, label):
    executable = Path(command[0])
    if not executable.is_absolute():
        executable = ROOT / executable
        command[0] = str(executable)
    if not executable.exists():
        raise RuntimeError(f'{label}: interpréteur absent ({executable}). Installez les dépendances indiquées dans le README.')
    print(f'[démarrage] {label}', flush=True)
    process = subprocess.Popen(command, cwd=ROOT / cwd, env=env)
    processes.append((label, process))
    return process


def cleanup(env):
    registry = env.get('SERVICE_REGISTRY_URL', '').rstrip('/')
    key = env.get('INTERNAL_API_KEY', '')
    for name, instance_id in registered:
        try:
            request_json(f'{registry}/api/v1/instances/{name}/{instance_id}/', key, method='DELETE')
        except Exception:
            pass
    for _, process in reversed(processes):
        if process.poll() is None:
            process.terminate()
    deadline = time.monotonic() + 8
    for _, process in reversed(processes):
        if process.poll() is None:
            try:
                process.wait(timeout=max(0.2, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                process.kill()


def main():
    env = load_env_file()
    api_key = env.get('INTERNAL_API_KEY', '')
    if not api_key:
        raise RuntimeError('INTERNAL_API_KEY doit être défini dans .env.')
    config_url = env['CONFIG_SERVICE_URL'].rstrip('/')
    registry_url = env['SERVICE_REGISTRY_URL'].rstrip('/')

    config = spawn([sys.executable, 'backend/config-service/server.py'], '.', env, 'Config Service :8501')
    registry = spawn([sys.executable, 'backend/registry-service/server.py'], '.', env, 'Service Registry :8500')
    wait_http(f'{config_url}/health/', config, 'Config Service')
    wait_http(f'{registry_url}/health/', registry, 'Service Registry')

    for name, directory, default_port in SERVICES:
        port = int(env.get(f'CARPOOL_{name.upper()}_PORT', default_port))
        python = f'{directory}/.venv/bin/python'
        process = spawn([python, 'manage.py', 'runserver', f'127.0.0.1:{port}', '--noreload'],
                        directory, env, f'{name} Service :{port}')
        base_url = f'http://127.0.0.1:{port}'
        wait_http(base_url + '/', process, f'{name} Service')
        instance_id = f'local-{os.getpid()}'
        request_json(f'{registry_url}/api/v1/instances/', api_key, method='POST', payload={
            'service': name, 'instance_id': instance_id, 'base_url': base_url,
        })
        registered.append((name, instance_id))
        print(f'[registre] {name} → {base_url}', flush=True)

    gateway_dir = 'backend/gateway-service'
    gateway_host = env.get('GATEWAY_HOST', '127.0.0.1')
    gateway_port = int(env.get('GATEWAY_PORT', '8080'))
    gateway = spawn([f'{gateway_dir}/.venv/bin/python', 'manage.py', 'runserver',
                     f'{gateway_host}:{gateway_port}', '--noreload'], gateway_dir, env,
                    f'API Gateway :{gateway_port}')
    wait_http(f'http://{gateway_host}:{gateway_port}/health/', gateway, 'API Gateway')

    messaging_dir = 'backend/messaging-service'
    worker = spawn(['backend/messaging-service/.venv/bin/python', 'manage.py', 'consume_events'],
                   messaging_dir, env, 'Consommateur RabbitMQ :messaging')
    print(f'\nCarPool est prêt : {env["CARPOOL_GATEWAY_URL"]}/', flush=True)
    print('Ctrl+C arrête les processus Python; PostgreSQL et RabbitMQ restent dans Docker.', flush=True)

    lease = int(env.get('REGISTRY_LEASE_SECONDS', '60'))
    heartbeat_every = max(5, lease // 3)
    try:
        while True:
            time.sleep(heartbeat_every)
            for label, process in processes:
                if process.poll() is not None:
                    raise RuntimeError(f'{label} s’est arrêté (code {process.returncode}).')
            for name, instance_id in registered:
                request_json(
                    f'{registry_url}/api/v1/instances/{name}/{instance_id}/heartbeat/',
                    api_key, method='PUT',
                )
    except KeyboardInterrupt:
        print('\nArrêt des services Python…', flush=True)
    finally:
        cleanup(env)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, HTTPError, URLError, ValueError) as exc:
        print(f'Erreur de démarrage: {exc}', file=sys.stderr, flush=True)
        cleanup(os.environ)
        raise SystemExit(1)
