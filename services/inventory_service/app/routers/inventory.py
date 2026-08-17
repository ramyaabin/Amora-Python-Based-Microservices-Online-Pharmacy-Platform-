import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.logic import StockState, apply_reservation, apply_release, apply_confirm, is_low_stock
from app.models import InventoryItem, Reservation, ReservationStatus
from app.schemas import (
    InventoryItemResponse,
    ReserveRequest,
    OrderScopedRequest,
    ReservationResult,
    ReservationLineResult,
)
from shared.authentication import get_current_user, CurrentUser
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/inventory", tags=["inventory"])
logger = logging.getLogger("inventory_service")


@router.get("/{medicine_id}", response_model=InventoryItemResponse)
async def get_inventory(medicine_id: str, db: AsyncSession = Depends(get_db)):
    item = await db.get(InventoryItem, medicine_id)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No inventory record for this medicine")
    return item


async def _publish_low_stock_if_needed(medicine_id: str, item: InventoryItem) -> None:
    if is_low_stock(StockState(item.available_quantity, item.reserved_quantity)):
        try:
            await publish_event(
                "inventory.low_stock",
                {"medicine_id": medicine_id, "available_quantity": item.available_quantity},
                correlation_id=get_correlation_id(),
            )
        except Exception:
            logger.exception("failed to publish inventory.low_stock event")


@router.post("/reserve", response_model=ReservationResult)
async def reserve(
    payload: ReserveRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """
    All-or-nothing reservation for every line item in the order. Locks each
    InventoryItem row (SELECT ... FOR UPDATE) inside a single transaction so
    concurrent reservations against the same medicine can't oversell it.

    Idempotent: if this order_id already has RESERVED rows, returns the
    existing reservation instead of reserving twice (safe to retry on
    network failure between Order Service and this service).
    """
    existing = (
        await db.execute(select(Reservation).where(Reservation.order_id == payload.order_id))
    ).scalars().all()
    if existing:
        line_items = [ReservationLineResult(medicine_id=r.medicine_id, quantity=r.quantity, status=r.status.value) for r in existing]
        overall = "RESERVED" if all(r.status == ReservationStatus.RESERVED for r in existing) else existing[0].status.value
        return ReservationResult(order_id=payload.order_id, status=overall, items=line_items)

    # Lock every involved row up front, in a stable order (by medicine_id) to avoid deadlocks
    # between two concurrent reservations that touch overlapping sets of medicines.
    locked_items: dict[str, InventoryItem] = {}
    for line in sorted(payload.items, key=lambda i: i.medicine_id):
        stmt = select(InventoryItem).where(InventoryItem.medicine_id == line.medicine_id).with_for_update()
        item = (await db.execute(stmt)).scalar_one_or_none()
        if not item:
            await db.rollback()
            try:
                await publish_event(
                    "inventory.reservation_failed",
                    {"order_id": payload.order_id, "reason": "unknown_medicine", "medicine_id": line.medicine_id},
                    correlation_id=get_correlation_id(),
                )
            except Exception:
                logger.exception("failed to publish inventory.reservation_failed event")
            return ReservationResult(
                order_id=payload.order_id,
                status="INSUFFICIENT_STOCK",
                items=[],
                reason=f"No inventory record for medicine {line.medicine_id}",
            )
        locked_items[line.medicine_id] = item

    # Check all lines can be satisfied before mutating anything.
    for line in payload.items:
        item = locked_items[line.medicine_id]
        _, ok = apply_reservation(StockState(item.available_quantity, item.reserved_quantity), line.quantity)
        if not ok:
            await db.rollback()
            try:
                await publish_event(
                    "inventory.reservation_failed",
                    {"order_id": payload.order_id, "reason": "insufficient_stock", "medicine_id": line.medicine_id},
                    correlation_id=get_correlation_id(),
                )
            except Exception:
                logger.exception("failed to publish inventory.reservation_failed event")
            return ReservationResult(
                order_id=payload.order_id,
                status="INSUFFICIENT_STOCK",
                items=[],
                reason=f"Insufficient stock for medicine {line.medicine_id}",
            )

    # All good - apply every line and record reservations.
    result_lines: list[ReservationLineResult] = []
    for line in payload.items:
        item = locked_items[line.medicine_id]
        new_state, _ = apply_reservation(StockState(item.available_quantity, item.reserved_quantity), line.quantity)
        item.available_quantity = new_state.available_quantity
        item.reserved_quantity = new_state.reserved_quantity
        db.add(Reservation(order_id=payload.order_id, medicine_id=line.medicine_id, quantity=line.quantity))
        result_lines.append(ReservationLineResult(medicine_id=line.medicine_id, quantity=line.quantity, status="RESERVED"))

    await db.commit()

    for line in payload.items:
        await _publish_low_stock_if_needed(line.medicine_id, locked_items[line.medicine_id])

    try:
        await publish_event(
            "inventory.reserved",
            {"order_id": payload.order_id, "items": [li.model_dump() for li in result_lines]},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish inventory.reserved event")

    return ReservationResult(order_id=payload.order_id, status="RESERVED", items=result_lines)


@router.post("/release", response_model=ReservationResult)
async def release(
    payload: OrderScopedRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """Compensating action: returns reserved stock to available for every
    RESERVED line of this order. Idempotent - releasing an order with no
    RESERVED rows (already released, or never reserved) is a no-op success,
    so Order Service can safely call this during retry/cleanup paths."""
    reservations = (
        await db.execute(
            select(Reservation).where(
                Reservation.order_id == payload.order_id, Reservation.status == ReservationStatus.RESERVED
            )
        )
    ).scalars().all()

    if not reservations:
        return ReservationResult(order_id=payload.order_id, status="NOOP", items=[])

    result_lines = []
    for reservation in sorted(reservations, key=lambda r: r.medicine_id):
        stmt = select(InventoryItem).where(InventoryItem.medicine_id == reservation.medicine_id).with_for_update()
        item = (await db.execute(stmt)).scalar_one()
        new_state = apply_release(StockState(item.available_quantity, item.reserved_quantity), reservation.quantity)
        item.available_quantity = new_state.available_quantity
        item.reserved_quantity = new_state.reserved_quantity
        reservation.status = ReservationStatus.RELEASED
        result_lines.append(ReservationLineResult(medicine_id=reservation.medicine_id, quantity=reservation.quantity, status="RELEASED"))

    await db.commit()

    try:
        await publish_event(
            "inventory.released",
            {"order_id": payload.order_id, "items": [li.model_dump() for li in result_lines]},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish inventory.released event")

    return ReservationResult(order_id=payload.order_id, status="RELEASED", items=result_lines)


@router.post("/confirm", response_model=ReservationResult)
async def confirm(
    payload: OrderScopedRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """Finalizes the sale: permanently removes RESERVED stock (does not
    return it to available_quantity). Idempotent like /release."""
    reservations = (
        await db.execute(
            select(Reservation).where(
                Reservation.order_id == payload.order_id, Reservation.status == ReservationStatus.RESERVED
            )
        )
    ).scalars().all()

    if not reservations:
        return ReservationResult(order_id=payload.order_id, status="NOOP", items=[])

    result_lines = []
    for reservation in sorted(reservations, key=lambda r: r.medicine_id):
        stmt = select(InventoryItem).where(InventoryItem.medicine_id == reservation.medicine_id).with_for_update()
        item = (await db.execute(stmt)).scalar_one()
        new_state = apply_confirm(StockState(item.available_quantity, item.reserved_quantity), reservation.quantity)
        item.available_quantity = new_state.available_quantity
        item.reserved_quantity = new_state.reserved_quantity
        reservation.status = ReservationStatus.CONFIRMED
        result_lines.append(ReservationLineResult(medicine_id=reservation.medicine_id, quantity=reservation.quantity, status="CONFIRMED"))

    await db.commit()

    try:
        await publish_event(
            "inventory.confirmed",
            {"order_id": payload.order_id, "items": [li.model_dump() for li in result_lines]},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish inventory.confirmed event")

    return ReservationResult(order_id=payload.order_id, status="CONFIRMED", items=result_lines)
