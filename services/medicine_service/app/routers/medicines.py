import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Medicine
from app.schemas import MedicineResponse, MedicineListResponse, StockAdjustRequest, SortField
from shared.authentication import get_current_user, require_roles, Role, CurrentUser
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/medicines", tags=["medicines"])
logger = logging.getLogger("medicine_service")

LOW_STOCK_THRESHOLD = 10


@router.get("", response_model=MedicineListResponse)
async def list_medicines(
    db: AsyncSession = Depends(get_db),
    q: str | None = Query(None, description="Search name/generic_name/manufacturer"),
    category: str | None = None,
    manufacturer: str | None = None,
    prescription_required: bool | None = None,
    min_price: float | None = None,
    max_price: float | None = None,
    in_stock_only: bool = False,
    sort: SortField = "name",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    stmt = select(Medicine).where(Medicine.active.is_(True))

    if q:
        like = f"%{q}%"
        stmt = stmt.where(
            or_(Medicine.name.ilike(like), Medicine.generic_name.ilike(like), Medicine.manufacturer.ilike(like))
        )
    if category:
        stmt = stmt.where(Medicine.category == category)
    if manufacturer:
        stmt = stmt.where(Medicine.manufacturer == manufacturer)
    if prescription_required is not None:
        stmt = stmt.where(Medicine.prescription_required.is_(prescription_required))
    if min_price is not None:
        stmt = stmt.where(Medicine.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Medicine.price <= max_price)
    if in_stock_only:
        stmt = stmt.where(Medicine.stock_quantity > 0)

    if sort == "price":
        stmt = stmt.order_by(Medicine.price.asc())
    elif sort == "newest":
        stmt = stmt.order_by(Medicine.created_at.desc())
    else:
        stmt = stmt.order_by(Medicine.name.asc())

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()

    return MedicineListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/categories", response_model=list[str])
async def list_categories(db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(Medicine.category).distinct().order_by(Medicine.category))).scalars().all()
    return rows


@router.get("/{medicine_id}", response_model=MedicineResponse)
async def get_medicine(medicine_id: str, db: AsyncSession = Depends(get_db)):
    medicine = await db.get(Medicine, medicine_id)
    if not medicine or not medicine.active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found")
    return medicine


@router.post("/{medicine_id}/adjust-stock", response_model=MedicineResponse)
async def adjust_stock(
    medicine_id: str,
    payload: StockAdjustRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """
    Internal-use endpoint called by Cart/Order/Inventory workflows to
    reserve/release stock. Any authenticated service-to-service call works
    for this demo phase; a later Inventory Service will own reservation
    semantics with proper row locking (see README roadmap).
    """
    medicine = await db.get(Medicine, medicine_id)
    if not medicine:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found")

    new_quantity = medicine.stock_quantity + payload.delta
    if new_quantity < 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Insufficient stock")

    medicine.stock_quantity = new_quantity
    await db.commit()
    await db.refresh(medicine)

    if new_quantity < LOW_STOCK_THRESHOLD:
        try:
            await publish_event(
                "medicine.low_stock",
                {"medicine_id": medicine.id, "name": medicine.name, "stock_quantity": new_quantity},
                correlation_id=get_correlation_id(),
            )
        except Exception:
            logger.exception("failed to publish medicine.low_stock event")

    return medicine
