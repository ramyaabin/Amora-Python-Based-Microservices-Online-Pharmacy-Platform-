from datetime import datetime

from pydantic import BaseModel


class DeliveryEventResponse(BaseModel):
    status: str
    created_at: datetime

    class Config:
        from_attributes = True


class DeliveryResponse(BaseModel):
    id: str
    order_id: str
    status: str
    address_line: str
    events: list[DeliveryEventResponse]
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class CreateDeliveryRequest(BaseModel):
    order_id: str
    address_line: str


class AdvanceStatusRequest(BaseModel):
    status: str
