"""
Minimal event-bus helpers around RabbitMQ (aio-pika) shared by every service.

Design:
- Single topic exchange "amora.events" (durable).
- Routing keys are dotted event names, e.g. "user.registered", "medicine.low_stock".
- Events carry only the minimal data consumers need (ids, not full payloads) -
  never publish prescription contents or payment credentials onto the bus.
- Publishers use `publish_event`, one-shot connect/publish/close - fine at this
  scale; a long-lived channel pool would be the next optimization.
- Consumers use `EventConsumer` which declares a durable, service-owned queue
  bound to one or more routing keys, with manual ack and a dead-letter exchange
  so poison messages don't loop forever.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

import aio_pika
from aio_pika.abc import AbstractIncomingMessage

RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://amora:amora@rabbitmq:5672/")
EXCHANGE_NAME = "amora.events"
DLX_NAME = "amora.events.dlx"

logger = logging.getLogger("amora.events")


def build_event(event_name: str, data: dict[str, Any], correlation_id: str | None = None) -> dict[str, Any]:
    return {
        "event_id": str(uuid.uuid4()),
        "event_name": event_name,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "correlation_id": correlation_id,
        "data": data,
    }


async def publish_event(routing_key: str, data: dict[str, Any], correlation_id: str | None = None) -> None:
    event = build_event(routing_key, data, correlation_id)
    connection = await aio_pika.connect_robust(RABBITMQ_URL)
    try:
        channel = await connection.channel()
        exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        message = aio_pika.Message(
            body=json.dumps(event).encode(),
            content_type="application/json",
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            message_id=event["event_id"],
        )
        await exchange.publish(message, routing_key=routing_key)
        logger.info("published event", extra={"extra_fields": {"routing_key": routing_key, "event_id": event["event_id"]}})
    finally:
        await connection.close()


class EventConsumer:
    """
    Declares a durable queue owned by `queue_name`, bound to `routing_keys`
    on the shared topic exchange, with a dead-letter exchange/queue for
    messages that repeatedly fail to process.
    """

    def __init__(self, queue_name: str, routing_keys: list[str]):
        self.queue_name = queue_name
        self.routing_keys = routing_keys
        self._connection: aio_pika.RobustConnection | None = None

    async def consume(self, handler: Callable[[dict[str, Any]], Awaitable[None]], max_retries: int = 3) -> None:
        self._connection = await aio_pika.connect_robust(RABBITMQ_URL)
        channel = await self._connection.channel()
        await channel.set_qos(prefetch_count=10)

        dlx = await channel.declare_exchange(DLX_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        dlq = await channel.declare_queue(f"{self.queue_name}.dlq", durable=True)
        await dlq.bind(dlx, routing_key="#")

        exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        queue = await channel.declare_queue(
            self.queue_name,
            durable=True,
            arguments={"x-dead-letter-exchange": DLX_NAME},
        )
        for key in self.routing_keys:
            await queue.bind(exchange, routing_key=key)

        logger.info("consumer ready", extra={"extra_fields": {"queue": self.queue_name, "keys": self.routing_keys}})

        async with queue.iterator() as queue_iter:
            message: AbstractIncomingMessage
            async for message in queue_iter:
                attempt = (message.headers or {}).get("x-attempt", 0) if message.headers else 0
                try:
                    payload = json.loads(message.body.decode())
                    await handler(payload)
                    await message.ack()
                except Exception:
                    logger.exception("event handler failed", extra={"extra_fields": {"attempt": attempt}})
                    if attempt + 1 >= max_retries:
                        await message.reject(requeue=False)  # -> DLQ
                    else:
                        await message.reject(requeue=False)
                        await asyncio.sleep(min(2 ** attempt, 10))
                        # re-publish with incremented attempt count (simple backoff-retry)
                        await self._republish_with_attempt(message, attempt + 1)

    async def _republish_with_attempt(self, message: AbstractIncomingMessage, attempt: int) -> None:
        channel = await self._connection.channel()
        exchange = await channel.declare_exchange(EXCHANGE_NAME, aio_pika.ExchangeType.TOPIC, durable=True)
        new_message = aio_pika.Message(
            body=message.body,
            headers={"x-attempt": attempt},
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        )
        await exchange.publish(new_message, routing_key=message.routing_key or "")

    async def close(self) -> None:
        if self._connection:
            await self._connection.close()
