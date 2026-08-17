from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class MedicineResponse(BaseModel):
    id: str
    sku: str
    name: str
    generic_name: str
    category: str
    manufacturer: str
    description: str
    price: float
    stock_quantity: int
    prescription_required: bool
    active: bool
    image_filename: str
    is_demo_data: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class MedicineListResponse(BaseModel):
    items: list[MedicineResponse]
    total: int
    page: int
    page_size: int


class StockAdjustRequest(BaseModel):
    delta: int = Field(..., description="Negative to decrement, positive to increment")
    reason: str = "manual_adjustment"


SortField = Literal["price", "name", "newest"]
