import json
import pika
from pika import BlockingConnection, ConnectionParameters, PlainCredentials

from ..config.settings import (
    RABBITMQ_HOST, RABBITMQ_PORT, RABBITMQ_USER, RABBITMQ_PASSWORD,
    CAMERA_EXCHANGE, CAMERA_ROUTING_KEY_PREFIX,
)

def _get_connection() -> BlockingConnection:
    credentials = PlainCredentials(RABBITMQ_USER, RABBITMQ_PASSWORD)
    params = ConnectionParameters(
        host=RABBITMQ_HOST,
        port=RABBITMQ_PORT,
        credentials=credentials,
        heartbeat=30,
        blocked_connection_timeout=30,
        connection_attempts=10,
        retry_delay=2,
    )
    return BlockingConnection(params)

def publish_camera_command(camera_code: str, command: str) -> None:
    routing_key = f"{CAMERA_ROUTING_KEY_PREFIX}{camera_code}"
    body = json.dumps({"cameraCode": camera_code, "command": command}).encode("utf-8")

    conn = _get_connection()
    try:
        ch = conn.channel()
        ch.exchange_declare(exchange=CAMERA_EXCHANGE, exchange_type="topic", durable=True)

        ch.basic_publish(
            exchange=CAMERA_EXCHANGE,
            routing_key=routing_key,
            body=body,
            properties=pika.BasicProperties(
                content_type="application/json",
                headers={"message_type": "command"},
                delivery_mode=2,
            ),
        )
        print(f"[PUBLISHER] Sent '{command}' to {camera_code} ({routing_key})")
    finally:
        try:
            conn.close()
        except Exception:
            pass
