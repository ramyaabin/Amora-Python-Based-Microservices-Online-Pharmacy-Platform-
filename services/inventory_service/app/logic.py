"""
Pure, DB-free arithmetic for stock reservation so the core "can we take this
many units" decision is unit-testable without a running Postgres instance.
The router wraps these with row-level locking (SELECT ... FOR UPDATE) and
persistence - see app/routers/inventory.py.
"""
from dataclasses import dataclass

LOW_STOCK_THRESHOLD = 10


@dataclass
class StockState:
    available_quantity: int
    reserved_quantity: int


def apply_reservation(state: StockState, quantity: int) -> tuple[StockState, bool]:
    """Returns (new_state, ok). If not ok, state is returned unchanged."""
    if quantity <= 0:
        return state, False
    if state.available_quantity < quantity:
        return state, False
    return StockState(state.available_quantity - quantity, state.reserved_quantity + quantity), True


def apply_release(state: StockState, quantity: int) -> StockState:
    """Moves `quantity` back from reserved to available. Clamped so a buggy
    double-release can't push reserved_quantity negative or fabricate stock."""
    released = min(quantity, state.reserved_quantity)
    return StockState(state.available_quantity + released, state.reserved_quantity - released)


def apply_confirm(state: StockState, quantity: int) -> StockState:
    """Permanently removes `quantity` from reserved (the sale is final;
    it does NOT go back into available_quantity)."""
    confirmed = min(quantity, state.reserved_quantity)
    return StockState(state.available_quantity, state.reserved_quantity - confirmed)


def is_low_stock(state: StockState) -> bool:
    return state.available_quantity < LOW_STOCK_THRESHOLD
