import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_db
from app.logic import is_valid_transition
from app.models import Delivery, DeliveryEvent, DeliveryStatus
from app.schemas import DeliveryResponse, CreateDeliveryRequest, AdvanceStatusRequest
from shared.authentication import get_current_user, require_roles, Role, CurrentUser
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/deliveries", tags=["deliveries"])
logger = logging.getLogger("delivery_service")


@router.post("", response_model=DeliveryResponse, status_code=status.HTTP_201_CREATED)
async def create_delivery(
    payload: CreateDeliveryRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """Idempotent on order_id - safe to call again on retry."""
    existing = (await db.execute(select(Delivery).where(Delivery.order_id == payload.order_id))).scalar_one_or_none()
    if existing:
        stmt = select(Delivery).options(selectinload(Delivery.events)).where(Delivery.id == existing.id)
        return (await db.execute(stmt)).scalar_one()

    delivery = Delivery(order_id=payload.order_id, user_id=current.id, address_line=payload.address_line)
    db.add(delivery)
    await db.flush()
    db.add(DeliveryEvent(delivery_id=delivery.id, status=DeliveryStatus.ORDER_CONFIRMED))
    await db.commit()

    stmt = select(Delivery).options(selectinload(Delivery.events)).where(Delivery.id == delivery.id)
    delivery = (await db.execute(stmt)).scalar_one()

    try:
        await publish_event(
            "delivery.created",
            {"order_id": delivery.order_id, "delivery_id": delivery.id},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish delivery.created event")

    return delivery


@router.get("/order/{order_id}", response_model=DeliveryResponse)
async def get_by_order(order_id: str, db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    stmt = select(Delivery).options(selectinload(Delivery.events)).where(Delivery.order_id == order_id)
    delivery = (await db.execute(stmt)).scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No delivery found for this order")
    if delivery.user_id != current.id and current.role not in (Role.ADMIN,):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No delivery found for this order")
    return delivery


@router.post("/{delivery_id}/advance", response_model=DeliveryResponse)
async def advance_status(
    delivery_id: str,
    payload: AdvanceStatusRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.ADMIN, Role.PHARMACIST)),
):
    """Staff-only: moves a delivery forward exactly one step in the fixed
    sequence (ORDER_CONFIRMED -> PREPARING -> ... -> DELIVERED). Rejects
    skips and backwards moves."""
    stmt = select(Delivery).options(selectinload(Delivery.events)).where(Delivery.id == delivery_id)
    delivery = (await db.execute(stmt)).scalar_one_or_none()
    if not delivery:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Delivery not found")

    try:
        target = DeliveryStatus(payload.status)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unknown status") from exc

    if not is_valid_transition(delivery.status, target):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot move from {delivery.status.value} to {target.value}",
        )

    delivery.status = target
    db.add(DeliveryEvent(delivery_id=delivery.id, status=target))
    await db.commit()

    stmt = select(Delivery).options(selectinload(Delivery.events)).where(Delivery.id == delivery.id)
    delivery = (await db.execute(stmt)).scalar_one()

    try:
        await publish_event(
            "delivery.status_changed",
            {"order_id": delivery.order_id, "delivery_id": delivery.id, "status": target.value},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish delivery.status_changed event")

    return delivery
