from datetime import datetime

from pydantic import BaseModel, Field


class ChargeRequest(BaseModel):
    order_id: str
    amount: float = Field(..., gt=0)
    currency: str = "USD"


class RefundRequest(BaseModel):
    order_id: str


class PaymentResponse(BaseModel):
    id: str
    order_id: str
    amount: float
    currency: str
    status: str
    provider: str
    provider_reference: str
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
