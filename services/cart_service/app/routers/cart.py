from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.clients import fetch_medicine
from app.database import get_db
from app.models import Cart, CartItem
from app.schemas import AddItemRequest, UpdateItemRequest, CartResponse, CartItemResponse
from shared.authentication import get_current_user, require_roles, Role, CurrentUser

router = APIRouter(prefix="/api/v1/cart", tags=["cart"])


async def _get_or_create_cart(db: AsyncSession, user_id: str) -> Cart:
    stmt = select(Cart).options(selectinload(Cart.items)).where(Cart.user_id == user_id)
    cart = (await db.execute(stmt)).scalar_one_or_none()
    if not cart:
        cart = Cart(user_id=user_id)
        db.add(cart)
        await db.commit()
        await db.refresh(cart, attribute_names=["items"])
    return cart


def _to_response(cart: Cart) -> CartResponse:
    items = [
        CartItemResponse(
            id=i.id,
            medicine_id=i.medicine_id,
            name=i.name_snapshot,
            price=float(i.price_snapshot),
            quantity=i.quantity,
            line_total=round(float(i.price_snapshot) * i.quantity, 2),
        )
        for i in cart.items
    ]
    subtotal = round(sum(i.line_total for i in items), 2)
    return CartResponse(id=cart.id, items=items, subtotal=subtotal)


@router.get("", response_model=CartResponse)
async def get_cart(db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    cart = await _get_or_create_cart(db, current.id)
    return _to_response(cart)


@router.post("/items", response_model=CartResponse, status_code=status.HTTP_201_CREATED)
async def add_item(
    payload: AddItemRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    medicine = await fetch_medicine(payload.medicine_id)
    if medicine["stock_quantity"] < payload.quantity:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Not enough stock available")

    cart = await _get_or_create_cart(db, current.id)
    existing = next((i for i in cart.items if i.medicine_id == payload.medicine_id), None)
    if existing:
        existing.quantity += payload.quantity
        existing.price_snapshot = str(medicine["price"])  # refresh price snapshot
        existing.name_snapshot = medicine["name"]
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                medicine_id=medicine["id"],
                quantity=payload.quantity,
                name_snapshot=medicine["name"],
                price_snapshot=str(medicine["price"]),
            )
        )
    await db.commit()
    cart = await _get_or_create_cart(db, current.id)
    return _to_response(cart)


@router.patch("/items/{item_id}", response_model=CartResponse)
async def update_item(
    item_id: str,
    payload: UpdateItemRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    cart = await _get_or_create_cart(db, current.id)
    item = next((i for i in cart.items if i.id == item_id), None)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found")
    item.quantity = payload.quantity
    await db.commit()
    cart = await _get_or_create_cart(db, current.id)
    return _to_response(cart)


@router.delete("/items/{item_id}", response_model=CartResponse)
async def remove_item(
    item_id: str,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    cart = await _get_or_create_cart(db, current.id)
    item = next((i for i in cart.items if i.id == item_id), None)
    if not item:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cart item not found")
    await db.delete(item)
    await db.commit()
    cart = await _get_or_create_cart(db, current.id)
    return _to_response(cart)


@router.delete("", response_model=CartResponse)
async def clear_cart(db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    cart = await _get_or_create_cart(db, current.id)
    for item in list(cart.items):
        await db.delete(item)
    await db.commit()
    cart = await _get_or_create_cart(db, current.id)
    return _to_response(cart)


@router.delete("/internal/{user_id}", response_model=CartResponse, include_in_schema=False)
async def clear_cart_for_user(
    user_id: str,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(require_roles(Role.ADMIN)),
):
    """
    Internal-only: lets a trusted backend caller (holding an ADMIN-role
    service-account token - see shared.authentication.create_service_token)
    clear a *specific* customer's cart by id. Needed because Order Service's
    async saga-continuation worker (app/worker.py) has no live customer HTTP
    request to forward a real bearer token from once a pharmacist decision
    arrives on the event bus - it only knows the order's user_id. Excluded
    from the public OpenAPI schema since it's not meant for customer or
    frontend use.
    """
    cart = await _get_or_create_cart(db, user_id)
    for item in list(cart.items):
        await db.delete(item)
    await db.commit()
    cart = await _get_or_create_cart(db, user_id)
    return _to_response(cart)
