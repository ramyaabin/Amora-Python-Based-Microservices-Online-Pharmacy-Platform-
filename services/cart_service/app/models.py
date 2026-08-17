import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    # owning user id comes from the validated JWT - never trust a client-supplied id
    user_id: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc)
    )

    items: Mapped[list["CartItem"]] = relationship(back_populates="cart", cascade="all, delete-orphan")


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("cart_id", "medicine_id", name="uq_cart_medicine"),)

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    cart_id: Mapped[str] = mapped_column(String, ForeignKey("carts.id"), nullable=False)
    # medicine_id references the Medicine Service's Medicine.id by value only -
    # NO cross-service foreign key, this service does not own that table.
    medicine_id: Mapped[str] = mapped_column(String, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # snapshot fields so the cart can render without a live call on every read
    name_snapshot: Mapped[str] = mapped_column(String, nullable=False)
    price_snapshot: Mapped[float] = mapped_column(String, nullable=False)  # stored as string-safe decimal text

    cart: Mapped["Cart"] = relationship(back_populates="items")
