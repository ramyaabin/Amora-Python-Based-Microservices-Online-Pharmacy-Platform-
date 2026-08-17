"""Unit tests for order line-total / response-shaping logic (no DB required)."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.routers.orders import _to_response
from app.models import Order, OrderItem, OrderStatus

_NOW = datetime.now(timezone.utc)


def test_order_response_computes_line_totals_and_status():
    order = Order(
        id="order-1", user_id="user-1", status=OrderStatus.PAYMENT_PENDING, subtotal=25.50, total=25.50,
        created_at=_NOW, updated_at=_NOW,
    )
    order.items = [
        OrderItem(id="i1", order_id="order-1", medicine_id="m1", name_snapshot="Demo Paracetamol", price_snapshot=10.00, quantity=2),
        OrderItem(id="i2", order_id="order-1", medicine_id="m2", name_snapshot="Demo Vitamin C", price_snapshot=5.50, quantity=1),
    ]
    response = _to_response(order)
    assert response.status == "PAYMENT_PENDING"
    assert response.items[0].line_total == 20.00
    assert response.items[1].line_total == 5.50
    assert response.total == 25.50


def test_cancelled_order_carries_reason():
    order = Order(
        id="order-2", user_id="user-1", status=OrderStatus.CANCELLED, subtotal=10.0, total=10.0,
        cancellation_reason="insufficient_stock", created_at=_NOW, updated_at=_NOW,
    )
    order.items = []
    response = _to_response(order)
    assert response.status == "CANCELLED"
    assert response.cancellation_reason == "insufficient_stock"
