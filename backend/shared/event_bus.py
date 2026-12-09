"""Best-effort durable event publisher for the RabbitMQ topic exchange."""

import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone

from shared.platform_client import platform_config


logger = logging.getLogger(__name__)


def publish_event(event_type, source, payload):
    """Publish a versioned domain event without blocking the user operation on broker failure."""
    try:
        import pika
        config = platform_config() or {}
        bus_config = config.get('event_bus', {})
        exchange = bus_config.get('exchange', os.getenv('EVENT_BUS_EXCHANGE', 'carpool.events'))
        event = {
            'id': str(uuid.uuid4()),
            'type': event_type,
            'version': 1,
            'source': source,
            'occurred_at': datetime.now(timezone.utc).isoformat(),
            'payload': payload,
        }
        parameters = pika.URLParameters(os.getenv(
            'RABBITMQ_URL', 'amqp://carpool_dev:carpool_dev@127.0.0.1:5672/%2F',
        ))
        parameters.connection_attempts = 1
        parameters.socket_timeout = 2
        connection = pika.BlockingConnection(parameters)
        try:
            channel = connection.channel()
            channel.exchange_declare(exchange=exchange, exchange_type='topic', durable=True)
            channel.confirm_delivery()
            channel.basic_publish(
                exchange=exchange,
                routing_key=event_type,
                body=json.dumps(event, separators=(',', ':'), ensure_ascii=False).encode(),
                properties=pika.BasicProperties(
                    content_type='application/json', delivery_mode=2,
                    message_id=event['id'], timestamp=int(time.time()),
                    type=event_type, app_id=source,
                ),
                mandatory=True,
            )
            # Pika raises NackError/UnroutableError on a negative confirmation;
            # a normal return means the broker acknowledged the publish.
            return event['id']
        finally:
            connection.close()
    except Exception:
        logger.exception('Événement %s non publié; le traitement principal continue.', event_type)
        return None
