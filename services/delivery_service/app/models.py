import uuid
from datetime import datetime, timezone
from enum import Enum as PyEnum

from sqlalchemy import String, DateTime, Enum as SAEnum, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class DeliveryStatus(str, PyEnum):
    ORDER_CONFIRMED = "ORDER_CONFIRMED"
    PREPARING = "PREPARING"
    PACKED = "PACKED"
    SHIPPED = "SHIPPED"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"


# Ordered so the frontend can render a linear timeline and grey out future steps.
STATUS_SEQUENCE = [
    DeliveryStatus.ORDER_CONFIRMED,
    DeliveryStatus.PREPARING,
    DeliveryStatus.PACKED,
    DeliveryStatus.SHIPPED,
    DeliveryStatus.OUT_FOR_DELIVERY,
    DeliveryStatus.DELIVERED,
]


class Delivery(Base):
    __tablename__ = "deliveries"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    order_id: Mapped[str] = mapped_column(String, index=True, unique=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    status: Mapped[DeliveryStatus] = mapped_column(SAEnum(DeliveryStatus), default=DeliveryStatus.ORDER_CONFIRMED)
    address_line: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    events: Mapped[list["DeliveryEvent"]] = relationship(
        back_populates="delivery", cascade="all, delete-orphan", order_by="DeliveryEvent.created_at"
    )


class DeliveryEvent(Base):
    """One row per status transition, giving the customer-facing timeline."""

    __tablename__ = "delivery_events"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    delivery_id: Mapped[str] = mapped_column(String, ForeignKey("deliveries.id"), nullable=False)
    status: Mapped[DeliveryStatus] = mapped_column(SAEnum(DeliveryStatus), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))

    delivery: Mapped["Delivery"] = relationship(back_populates="events")
