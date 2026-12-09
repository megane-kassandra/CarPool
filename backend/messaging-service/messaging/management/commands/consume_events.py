import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone as datetime_timezone
from urllib.error import HTTPError, URLError

import pika
from django.core.management.base import BaseCommand
from django.utils import timezone

from messaging.models import EventInbox
from shared.platform_client import PlatformUnavailable, platform_config


logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Consomme les événements trip.* et booking.* depuis RabbitMQ.'

    def handle(self, *args, **options):
        while True:
            try:
                self.consume()
            except (pika.exceptions.AMQPError, OSError, HTTPError, URLError,
                    ValueError, PlatformUnavailable) as exc:
                logger.warning('Bus indisponible (%s); nouvelle tentative dans 3 secondes.', exc)
                time.sleep(3)

    def consume(self):
        config = platform_config(required=True)
        bus = config.get('event_bus', {})
        exchange = bus.get('exchange', os.getenv('EVENT_BUS_EXCHANGE', 'carpool.events'))
        queue_name = bus.get('messaging_queue', 'carpool.messaging-events')
        bindings = bus.get('messaging_bindings', ['trip.*', 'booking.*'])
        parameters = pika.URLParameters(os.getenv(
            'RABBITMQ_URL', 'amqp://carpool_dev:carpool_dev@127.0.0.1:5672/%2F',
        ))
        parameters.connection_attempts = 1
        parameters.socket_timeout = 3
        connection = pika.BlockingConnection(parameters)
        channel = connection.channel()
        channel.exchange_declare(exchange=exchange, exchange_type='topic', durable=True)
        channel.queue_declare(queue=queue_name, durable=True)
        for binding in bindings:
            channel.queue_bind(queue=queue_name, exchange=exchange, routing_key=binding)
        channel.basic_qos(prefetch_count=10)

        def handle_event(ch, method, properties, body):
            try:
                event = json.loads(body)
                event_id = uuid.UUID(event['id'])
                occurred_at = datetime.fromisoformat(event['occurred_at'].replace('Z', '+00:00'))
                if not isinstance(event.get('payload', {}), dict):
                    raise ValueError('payload must be a JSON object')
                if timezone.is_naive(occurred_at):
                    occurred_at = timezone.make_aware(occurred_at, timezone=datetime_timezone.utc)
                EventInbox.objects.get_or_create(
                    event_id=event_id,
                    defaults={
                        'event_type': event['type'], 'source': event['source'],
                        'payload': event.get('payload', {}), 'occurred_at': occurred_at,
                    },
                )
                ch.basic_ack(delivery_tag=method.delivery_tag)
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                logger.exception('Événement RabbitMQ invalide; message écarté.')
                ch.basic_reject(delivery_tag=method.delivery_tag, requeue=False)
            except Exception:
                logger.exception('Événement non enregistré; RabbitMQ le remet en file.')
                ch.basic_nack(delivery_tag=method.delivery_tag, requeue=True)

        self.stdout.write(self.style.SUCCESS(f'Consommation active: {queue_name} ← {", ".join(bindings)}'))
        channel.basic_consume(queue=queue_name, on_message_callback=handle_event, auto_ack=False)
        try:
            channel.start_consuming()
        finally:
            if connection.is_open:
                connection.close()
