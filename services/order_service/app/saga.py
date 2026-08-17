"""
The parts of the checkout saga that run identically whether triggered
synchronously (inside the create_order request, once no prescription review
is needed or one was already approved) or asynchronously (by app/worker.py,
resuming an order after a pharmacist approves/rejects a linked prescription).

    ...reserve_inventory already done by this point...
                 |
                 v
        charge_payment(order.total)
           /                \
       success             failure
          |                    |
   confirm_inventory     release_inventory
          |                    |
   create_delivery        status=CANCELLED
          |                (reason=payment_declined)
   status=PAID              publish order.cancelled
          |
   publish order.paid

Delivery gets a placeholder demo address, since Customer Service (saved
addresses) doesn't exist yet in this project - see README roadmap.
"""
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.clients import charge_payment, confirm_inventory, create_delivery, release_inventory
from app.models import Order, OrderStatus
from shared.events import publish_event
from shared.utilities import get_correlation_id

logger = logging.getLogger("order_service")

DEMO_DELIVERY_ADDRESS = "Amora Demo Address, 1 Portfolio Way, Sample City"


async def complete_payment_and_fulfillment(db: AsyncSession, order: Order, bearer_token: str) -> Order:
    payment = await charge_payment(order.id, float(order.total), bearer_token)

    if payment["status"] == "SUCCEEDED":
        await confirm_inventory(order.id, bearer_token)
        await create_delivery(order.id, DEMO_DELIVERY_ADDRESS, bearer_token)
        order.status = OrderStatus.PAID
        await db.commit()
        await db.refresh(order, attribute_names=["items"])
        try:
            await publish_event(
                "order.paid",
                {"order_id": order.id, "user_id": order.user_id, "payment_id": payment["id"]},
                correlation_id=get_correlation_id(),
            )
        except Exception:
            logger.exception("failed to publish order.paid event")
    else:
        await release_inventory(order.id, bearer_token)
        order.status = OrderStatus.CANCELLED
        order.cancellation_reason = f"payment_declined:{payment.get('failure_reason')}"
        await db.commit()
        await db.refresh(order, attribute_names=["items"])
        try:
            await publish_event(
                "order.cancelled",
                {"order_id": order.id, "user_id": order.user_id, "reason": order.cancellation_reason},
                correlation_id=get_correlation_id(),
            )
        except Exception:
            logger.exception("failed to publish order.cancelled event")

    return order
