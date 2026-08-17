"""
Unit tests for the pure reservation arithmetic (app/logic.py) - no DB
required. Row-locking/transaction behavior is exercised by the integration
flow in the README's verification steps, run against docker-compose.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.logic import StockState, apply_reservation, apply_release, apply_confirm, is_low_stock, LOW_STOCK_THRESHOLD


def test_reservation_succeeds_when_stock_available():
    state = StockState(available_quantity=50, reserved_quantity=0)
    new_state, ok = apply_reservation(state, 10)
    assert ok is True
    assert new_state.available_quantity == 40
    assert new_state.reserved_quantity == 10


def test_reservation_fails_when_insufficient_stock():
    state = StockState(available_quantity=5, reserved_quantity=0)
    new_state, ok = apply_reservation(state, 10)
    assert ok is False
    assert new_state == state  # unchanged on failure


def test_reservation_rejects_zero_or_negative_quantity():
    state = StockState(available_quantity=50, reserved_quantity=0)
    _, ok = apply_reservation(state, 0)
    assert ok is False


def test_release_moves_reserved_back_to_available():
    state = StockState(available_quantity=40, reserved_quantity=10)
    new_state = apply_release(state, 10)
    assert new_state.available_quantity == 50
    assert new_state.reserved_quantity == 0


def test_release_is_clamped_against_double_release():
    # Only 5 actually reserved; a buggy caller asking to release 10 should
    # only give back what was really held, never fabricate stock.
    state = StockState(available_quantity=40, reserved_quantity=5)
    new_state = apply_release(state, 10)
    assert new_state.reserved_quantity == 0
    assert new_state.available_quantity == 45


def test_confirm_permanently_removes_reserved_stock():
    state = StockState(available_quantity=40, reserved_quantity=10)
    new_state = apply_confirm(state, 10)
    assert new_state.reserved_quantity == 0
    assert new_state.available_quantity == 40  # NOT returned to available


def test_low_stock_threshold_boundary():
    assert is_low_stock(StockState(LOW_STOCK_THRESHOLD - 1, 0)) is True
    assert is_low_stock(StockState(LOW_STOCK_THRESHOLD, 0)) is False
