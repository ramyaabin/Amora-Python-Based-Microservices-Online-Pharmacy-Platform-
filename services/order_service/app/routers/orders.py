import logging

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.clients import (
    fetch_cart,
    clear_cart,
    reserve_inventory,
    release_inventory,
    fetch_medicine_prescription_flags,
    fetch_unclaimed_prescriptions,
    link_prescription_to_order,
)
from app.saga import complete_payment_and_fulfillment
from app.database import get_db
from app.models import Order, OrderItem, OrderStatus
from app.schemas import OrderResponse, OrderItemResponse
from shared.authentication import get_current_user, CurrentUser
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/orders", tags=["orders"])
logger = logging.getLogger("order_service")

_bearer_scheme = HTTPBearer()


def _to_response(order: Order) -> OrderResponse:
    items = [
        OrderItemResponse(
            id=i.id,
            medicine_id=i.medicine_id,
            name=i.name_snapshot,
            price=float(i.price_snapshot),
            quantity=i.quantity,
            line_total=round(float(i.price_snapshot) * i.quantity, 2),
        )
        for i in order.items
    ]
    return OrderResponse(
        id=order.id,
        status=order.status.value,
        items=items,
        subtotal=float(order.subtotal),
        total=float(order.total),
        cancellation_reason=order.cancellation_reason,
        created_at=order.created_at,
        updated_at=order.updated_at,
    )


async def _load_order(db: AsyncSession, order_id: str, user_id: str) -> Order:
    stmt = select(Order).options(selectinload(Order.items)).where(Order.id == order_id, Order.user_id == user_id)
    order = (await db.execute(stmt)).scalar_one_or_none()
    if not order:
        # 404 rather than 403 so we don't confirm to a caller that an order
        # belonging to someone else exists.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
async def create_order(
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
):
    """
    Full checkout saga:

        1. Read the customer's cart from Cart Service.
        2. Create the Order (+ OrderItems, price-snapshotted) as PENDING.
        3. Reserve stock for every line item via Inventory Service.
           - failure -> CANCELLED (reason=insufficient_stock or similar).
        4. Check whether any line item requires a prescription (Medicine
           Service).
           - none required -> pay + fulfill immediately (step 5).
           - required, and the customer has an already-APPROVED, unclaimed
             prescription -> link it, then pay + fulfill immediately.
           - required, and the customer has an uploaded-but-not-yet-decided
             prescription -> link it, order becomes PRESCRIPTION_REVIEW and
             the saga PAUSES here. app/worker.py resumes it asynchronously
             once a pharmacist approves/rejects (see prescription.approved /
             prescription.rejected event handling).
           - required, and nothing is uploaded at all -> CANCELLED
             (reason=prescription_required_not_uploaded), inventory released.
        5. Pay + fulfill (app/saga.py): charge payment, then either confirm
           inventory + create a delivery + PAID, or release inventory +
           CANCELLED on a declined charge.
        6. Cart is cleared once the order is safely past PENDING.
    """
    token = credentials.credentials
    cart = await fetch_cart(token)
    if not cart["items"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot create an order from an empty cart")

    order = Order(user_id=current.id, status=OrderStatus.PENDING, subtotal=cart["subtotal"], total=cart["subtotal"])
    for line in cart["items"]:
        order.items.append(
            OrderItem(
                medicine_id=line["medicine_id"],
                name_snapshot=line["name"],
                price_snapshot=line["price"],
                quantity=line["quantity"],
            )
        )
    db.add(order)
    await db.commit()
    await db.refresh(order, attribute_names=["items"])

    try:
        await publish_event(
            "order.created",
            {"order_id": order.id, "user_id": current.id, "total": float(order.total)},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish order.created event")

    reservation = await reserve_inventory(
        order.id, [{"medicine_id": i.medicine_id, "quantity": i.quantity} for i in order.items], token
    )

    if reservation["status"] != "RESERVED":
        reason = reservation.get("reason") or "Inventory reservation failed"
        order.status = OrderStatus.CANCELLED
        order.cancellation_reason = reason
        await db.commit()
        await db.refresh(order, attribute_names=["items"])
        try:
            await publish_event(
                "order.cancelled",
                {"order_id": order.id, "user_id": current.id, "reason": reason},
                correlation_id=get_correlation_id(),
            )
        except Exception:
            logger.exception("failed to publish order.cancelled event")
        return _to_response(order)

    prescription_flags = await fetch_medicine_prescription_flags([i.medicine_id for i in order.items])
    requires_prescription = any(prescription_flags.get(i.medicine_id, False) for i in order.items)

    if not requires_prescription:
        order = await complete_payment_and_fulfillment(db, order, token)
        if order.status == OrderStatus.PAID:
            await clear_cart(token)
        return _to_response(order)

    # Prescription required: look for something the customer already uploaded.
    unclaimed = await fetch_unclaimed_prescriptions(token)
    approved = next((p for p in unclaimed if p["status"] == "APPROVED"), None)
    pending = next((p for p in unclaimed if p["status"] in ("UPLOADED", "PENDING_REVIEW", "UNDER_REVIEW", "REQUIRES_CLARIFICATION")), None)

    if approved:
        await link_prescription_to_order(approved["id"], order.id, token)
        order.status = OrderStatus.CONFIRMED
        await db.commit()
        await db.refresh(order, attribute_names=["items"])
        order = await complete_payment_and_fulfillment(db, order, token)
        if order.status == OrderStatus.PAID:
            await clear_cart(token)
        return _to_response(order)

    if pending:
        await link_prescription_to_order(pending["id"], order.id, token)
        order.status = OrderStatus.PRESCRIPTION_REVIEW
        await db.commit()
        await db.refresh(order, attribute_names=["items"])
        try:
            await publish_event(
                "order.awaiting_prescription",
                {"order_id": order.id, "user_id": current.id, "prescription_id": pending["id"]},
                correlation_id=get_correlation_id(),
            )
        except Exception:
            logger.exception("failed to publish order.awaiting_prescription event")
        # Cart is intentionally NOT cleared yet - the order isn't guaranteed
        # to complete until a pharmacist reviews the linked prescription.
        return _to_response(order)

    # Nothing uploaded at all for a cart that needs one.
    await release_inventory(order.id, token)
    order.status = OrderStatus.CANCELLED
    order.cancellation_reason = "prescription_required_not_uploaded"
    await db.commit()
    await db.refresh(order, attribute_names=["items"])
    try:
        await publish_event(
            "order.cancelled",
            {"order_id": order.id, "user_id": current.id, "reason": order.cancellation_reason},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish order.cancelled event")
    return _to_response(order)


@router.get("", response_model=list[OrderResponse])
async def list_orders(db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    stmt = (
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.user_id == current.id)
        .order_by(Order.created_at.desc())
    )
    orders = (await db.execute(stmt)).scalars().all()
    return [_to_response(o) for o in orders]


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(order_id: str, db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    order = await _load_order(db, order_id, current.id)
    return _to_response(order)


@router.post("/{order_id}/cancel", response_model=OrderResponse)
async def cancel_order(
    order_id: str,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
):
    """Customer-initiated cancellation while payment hasn't happened yet.
    Releases any reserved inventory as a compensating action."""
    order = await _load_order(db, order_id, current.id)
    if order.status not in (OrderStatus.PENDING, OrderStatus.PRESCRIPTION_REVIEW, OrderStatus.CONFIRMED, OrderStatus.PAYMENT_PENDING):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=f"Order in status {order.status.value} cannot be cancelled"
        )

    await release_inventory(order.id, credentials.credentials)

    order.status = OrderStatus.CANCELLED
    order.cancellation_reason = "cancelled_by_customer"
    await db.commit()
    await db.refresh(order, attribute_names=["items"])

    try:
        await publish_event(
            "order.cancelled",
            {"order_id": order.id, "user_id": current.id, "reason": "cancelled_by_customer"},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish order.cancelled event")

    return _to_response(order)
