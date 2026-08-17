import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import String, Integer, Numeric, DateTime, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class OrderStatus(str, PyEnum):
    """
    Full lifecycle per the project spec. Only a subset is actually reachable
    today, since Prescription and Payment Services don't exist yet:

        PENDING -> (inventory reserve) -> PAYMENT_PENDING -> CANCELLED
                                        \\-> CANCELLED (reservation failed)

    PRESCRIPTION_REVIEW, CONFIRMED, PAID, PREPARING, SHIPPED, DELIVERED,
    REFUNDED are defined now so the schema doesn't need a breaking migration
    when Prescription/Payment/Delivery Services land, but nothing in this
    codebase transitions an order into them yet.
    """

    PENDING = "PENDING"
    PRESCRIPTION_REVIEW = "PRESCRIPTION_REVIEW"
    CONFIRMED = "CONFIRMED"
    PAYMENT_PENDING = "PAYMENT_PENDING"
    PAID = "PAID"
    PREPARING = "PREPARING"
    SHIPPED = "SHIPPED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    REFUNDED = "REFUNDED"


class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # owning user id comes from the validated JWT - never trust a client-supplied id
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    status: Mapped[OrderStatus] = mapped_column(SAEnum(OrderStatus), default=OrderStatus.PENDING, nullable=False)
    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    total: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    cancellation_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    order_id: Mapped[str] = mapped_column(String, ForeignKey("orders.id"), nullable=False)
    # medicine_id references the Medicine Service's Medicine.id by value only -
    # NO cross-service foreign key, this service does not own that table.
    medicine_id: Mapped[str] = mapped_column(String, nullable=False)
    name_snapshot: Mapped[str] = mapped_column(String, nullable=False)
    # price is snapshotted at order-creation time and never recalculated from
    # the current Medicine Service price after that, per project spec section 14.
    price_snapshot: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="items")
