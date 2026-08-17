"""
Notification Service's RabbitMQ consumer.

Runs as its own process (see Dockerfile CMD) rather than inside the FastAPI
app's event loop, mirroring how you'd deploy a consumer worker independently
from the (very small) health-check API in a real system.

Currently handled events:
  - user.registered      -> "send" a welcome email (logged, not actually sent)
  - medicine.low_stock    -> "send" a low-stock alert to ops (logged)

Consumers are idempotent-by-design here (logging a duplicate welcome email is
harmless); a persistence-backed dedupe table keyed by event_id would be the
next step for side-effects that aren't safely repeatable (see README).
"""
import asyncio
import logging
from typing import Any

from shared.events import EventConsumer
from shared.logging import configure_logging

SERVICE_NAME = "notification_service"
logger = configure_logging(SERVICE_NAME)


async def handle_event(payload: dict[str, Any]) -> None:
    event_name = payload.get("event_name")
    data = payload.get("data", {})
    correlation_id = payload.get("correlation_id")

    if event_name == "user.registered":
        logger.info(
            "sending welcome email",
            extra={"extra_fields": {"email": data.get("email"), "correlation_id": correlation_id}},
        )
    elif event_name == "medicine.low_stock":
        logger.info(
            "sending low-stock alert to ops",
            extra={
                "extra_fields": {
                    "medicine_id": data.get("medicine_id"),
                    "name": data.get("name"),
                    "stock_quantity": data.get("stock_quantity"),
                    "correlation_id": correlation_id,
                }
            },
        )
    elif event_name == "order.created":
        logger.info(
            "sending order confirmation email (order received)",
            extra={"extra_fields": {"order_id": data.get("order_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "order.confirmed":
        logger.info(
            "sending order confirmed notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "status": data.get("status"), "correlation_id": correlation_id}},
        )
    elif event_name == "order.cancelled":
        logger.info(
            "sending order cancelled notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "reason": data.get("reason"), "correlation_id": correlation_id}},
        )
    elif event_name == "order.paid":
        logger.info(
            "sending payment confirmation / order paid notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "order.awaiting_prescription":
        logger.info(
            "sending 'your order is awaiting pharmacist review' notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "prescription_id": data.get("prescription_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "prescription.uploaded":
        logger.info(
            "notifying pharmacist queue of new upload",
            extra={"extra_fields": {"prescription_id": data.get("prescription_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "prescription.approved":
        logger.info(
            "sending prescription approved notification",
            extra={"extra_fields": {"prescription_id": data.get("prescription_id"), "order_id": data.get("order_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "prescription.rejected":
        logger.info(
            "sending prescription rejected notification",
            extra={"extra_fields": {"prescription_id": data.get("prescription_id"), "order_id": data.get("order_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "prescription.clarification_requested":
        logger.info(
            "sending prescription clarification-needed notification",
            extra={"extra_fields": {"prescription_id": data.get("prescription_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "payment.succeeded":
        logger.info(
            "sending payment receipt",
            extra={"extra_fields": {"order_id": data.get("order_id"), "amount": data.get("amount"), "correlation_id": correlation_id}},
        )
    elif event_name == "payment.failed":
        logger.info(
            "sending payment failed notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "reason": data.get("reason"), "correlation_id": correlation_id}},
        )
    elif event_name == "payment.refunded":
        logger.info(
            "sending refund confirmation",
            extra={"extra_fields": {"order_id": data.get("order_id"), "amount": data.get("amount"), "correlation_id": correlation_id}},
        )
    elif event_name == "delivery.created":
        logger.info(
            "sending delivery scheduled notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "delivery.status_changed":
        logger.info(
            "sending delivery status update notification",
            extra={"extra_fields": {"order_id": data.get("order_id"), "status": data.get("status"), "correlation_id": correlation_id}},
        )
    elif event_name == "inventory.reserved":
        logger.info(
            "inventory reserved for order",
            extra={"extra_fields": {"order_id": data.get("order_id"), "correlation_id": correlation_id}},
        )
    elif event_name == "inventory.reservation_failed":
        logger.info(
            "inventory reservation failed for order",
            extra={"extra_fields": {"order_id": data.get("order_id"), "reason": data.get("reason"), "correlation_id": correlation_id}},
        )
    elif event_name == "inventory.low_stock":
        logger.info(
            "sending low-stock alert to ops (inventory)",
            extra={
                "extra_fields": {
                    "medicine_id": data.get("medicine_id"),
                    "available_quantity": data.get("available_quantity"),
                    "correlation_id": correlation_id,
                }
            },
        )
    else:
        logger.info("ignoring unrecognized event", extra={"extra_fields": {"event_name": event_name}})


async def main() -> None:
    consumer = EventConsumer(
        queue_name="notification_service.events",
        routing_keys=["user.registered", "medicine.low_stock", "order.*", "inventory.*", "prescription.*", "payment.*", "delivery.*"],
    )
    logger.info("notification_service consumer starting")
    try:
        await consumer.consume(handle_event)
    finally:
        await consumer.close()


if __name__ == "__main__":
    asyncio.run(main())
