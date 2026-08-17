from datetime import datetime

from pydantic import BaseModel, Field


class InventoryItemResponse(BaseModel):
    medicine_id: str
    available_quantity: int
    reserved_quantity: int
    updated_at: datetime

    class Config:
        from_attributes = True


class ReservationLineItem(BaseModel):
    medicine_id: str
    quantity: int = Field(..., ge=1)


class ReserveRequest(BaseModel):
    order_id: str
    items: list[ReservationLineItem]


class OrderScopedRequest(BaseModel):
    order_id: str


class ReservationLineResult(BaseModel):
    medicine_id: str
    quantity: int
    status: str


class ReservationResult(BaseModel):
    order_id: str
    status: str  # "RESERVED" | "INSUFFICIENT_STOCK" | "RELEASED" | "CONFIRMED" | "NOOP"
    items: list[ReservationLineResult]
    reason: str | None = None
