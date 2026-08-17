"""Unit tests for cart subtotal/line-total calculation logic."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routers.cart import _to_response
from app.models import Cart, CartItem


def test_subtotal_sums_line_totals():
    cart = Cart(id="cart-1", user_id="user-1")
    cart.items = [
        CartItem(id="i1", cart_id="cart-1", medicine_id="m1", quantity=2, name_snapshot="A", price_snapshot="10.00"),
        CartItem(id="i2", cart_id="cart-1", medicine_id="m2", quantity=1, name_snapshot="B", price_snapshot="5.50"),
    ]
    response = _to_response(cart)
    assert response.items[0].line_total == 20.00
    assert response.items[1].line_total == 5.50
    assert response.subtotal == 25.50
