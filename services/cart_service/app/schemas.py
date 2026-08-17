from pydantic import BaseModel, Field


class AddItemRequest(BaseModel):
    medicine_id: str
    quantity: int = Field(1, ge=1, le=99)


class UpdateItemRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=99)


class CartItemResponse(BaseModel):
    id: str
    medicine_id: str
    name: str
    price: float
    quantity: int
    line_total: float

    class Config:
        from_attributes = True


class CartResponse(BaseModel):
    id: str
    items: list[CartItemResponse]
    subtotal: float
