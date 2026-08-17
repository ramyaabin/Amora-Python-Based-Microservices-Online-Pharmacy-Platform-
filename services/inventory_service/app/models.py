import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import String, Integer, DateTime, Enum as SAEnum, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class ReservationStatus(str, PyEnum):
    RESERVED = "RESERVED"
    RELEASED = "RELEASED"
    CONFIRMED = "CONFIRMED"


class InventoryItem(Base):
    """
    One row per medicine this service tracks. NOT a foreign key into
    medicine_db - medicine_id is a plain value reference, matching the
    "no cross-service database foreign keys" rule. Bootstrapped from the
    Medicine Service's current stock via app/seed_inventory.py, then owned
    independently from that point on.

    available_quantity: sellable right now.
    reserved_quantity:  held against in-flight orders, not yet confirmed
                         (i.e. not yet permanently deducted).
    """

    __tablename__ = "inventory_items"

    medicine_id: Mapped[str] = mapped_column(String, primary_key=True)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reserved_quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )


class Reservation(Base):
    """
    One row per (order_id, medicine_id) reservation. Existence of a row
    with status=RESERVED for a given order_id is what makes /reserve,
    /release, and /confirm idempotent under retries.
    """

    __tablename__ = "reservations"
    __table_args__ = (UniqueConstraint("order_id", "medicine_id", name="uq_reservation_order_medicine"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    order_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    medicine_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[ReservationStatus] = mapped_column(SAEnum(ReservationStatus), default=ReservationStatus.RESERVED)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )
