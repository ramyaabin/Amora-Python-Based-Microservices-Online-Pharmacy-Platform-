from datetime import datetime

from pydantic import BaseModel


class OrderItemResponse(BaseModel):
    id: str
    medicine_id: str
    name: str
    price: float
    quantity: int
    line_total: float

    class Config:
        from_attributes = True


class OrderResponse(BaseModel):
    id: str
    status: str
    items: list[OrderItemResponse]
    subtotal: float
    total: float
    cancellation_reason: str | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
