"""
Order Service's RabbitMQ consumer - the asynchronous half of the checkout
saga. Runs as its own process/container (see Dockerfile + docker-compose's
`order_worker` service), mirroring notification_service's consumer/worker
split.

Listens for the pharmacist's decision on a prescription that create_order
paused an order on (see routers/orders.py's PRESCRIPTION_REVIEW branch):

    prescription.approved -> resume the saga: charge payment, confirm
                              inventory, create delivery -> PAID (or
                              CANCELLED if the charge is declined).
    prescription.rejected -> release the reserved inventory, order -> CANCELLED.

Only acts on orders currently in PRESCRIPTION_REVIEW status, and only on
Prescription events that carry an order_id (a prescription approved/rejected
with no order attached - e.g. reviewed before any checkout - is silently
ignored here; that's expected, not an error).

Uses shared.authentication.create_service_token() for its outbound calls
since there's no end-user HTTP request in flight to forward a token from.
"""
import asyncio
import logging
from typing import Any

from sqlalchemy import select

from app.clients import fetch_cart  # noqa: F401  (imported for symmetry/future cart-clear-by-user-id support)
from app.database import SessionLocal
from app.models import Order, OrderStatus
from app.saga import complete_payment_and_fulfillment
from shared.authentication import create_service_token
from shared.events import EventConsumer, publish_event
from shared.logging import configure_logging
from shared.utilities import get_correlation_id

SERVICE_NAME = "order_service"
logger = configure_logging(SERVICE_NAME)


async def _load_order_awaiting_review(db, order_id: str) -> Order | None:
    stmt = select(Order).where(Order.id == order_id, Order.status == OrderStatus.PRESCRIPTION_REVIEW)
    return (await db.execute(stmt)).scalar_one_or_none()


async def handle_event(payload: dict[str, Any]) -> None:
    event_name = payload.get("event_name")
    data = payload.get("data", {})
    order_id = data.get("order_id")

    if event_name not in ("prescription.approved", "prescription.rejected") or not order_id:
        return

    async with SessionLocal() as db:
        order = await _load_order_awaiting_review(db, order_id)
        if not order:
            logger.info(
                "no PRESCRIPTION_REVIEW order matches this event, ignoring",
                extra={"extra_fields": {"order_id": order_id, "event_name": event_name}},
            )
            return

        token = create_service_token()

        if event_name == "prescription.approved":
            order.status = OrderStatus.CONFIRMED
            await db.commit()
            await db.refresh(order, attribute_names=["items"])
            order = await complete_payment_and_fulfillment(db, order, token)
            if order.status == OrderStatus.PAID:
                from app.clients import clear_cart_for_user

                await clear_cart_for_user(order.user_id, token)
            logger.info("resumed order after prescription approval", extra={"extra_fields": {"order_id": order_id}})
        else:  # prescription.rejected
            from app.clients import release_inventory

            await release_inventory(order.id, token)
            order.status = OrderStatus.CANCELLED
            order.cancellation_reason = "prescription_rejected"
            await db.commit()
            try:
                await publish_event(
                    "order.cancelled",
                    {"order_id": order.id, "user_id": order.user_id, "reason": "prescription_rejected"},
                    correlation_id=get_correlation_id(),
                )
            except Exception:
                logger.exception("failed to publish order.cancelled event")
            logger.info("cancelled order after prescription rejection", extra={"extra_fields": {"order_id": order_id}})


async def main() -> None:
    consumer = EventConsumer(
        queue_name="order_service.prescription_decisions",
        routing_keys=["prescription.approved", "prescription.rejected"],
    )
    logger.info("order_service saga-continuation consumer starting")
    try:
        await consumer.consume(handle_event)
    finally:
        await consumer.close()


if __name__ == "__main__":
    asyncio.run(main())
