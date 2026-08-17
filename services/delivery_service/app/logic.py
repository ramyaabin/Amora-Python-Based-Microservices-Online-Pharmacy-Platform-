"""Pure helpers for delivery status progression - unit-testable without a DB."""
from app.models import DeliveryStatus, STATUS_SEQUENCE


def next_valid_statuses(current: DeliveryStatus) -> list[DeliveryStatus]:
    """A delivery can only move forward one step at a time along
    STATUS_SEQUENCE - no skipping steps, no going backwards."""
    try:
        idx = STATUS_SEQUENCE.index(current)
    except ValueError:
        return []
    if idx + 1 >= len(STATUS_SEQUENCE):
        return []
    return [STATUS_SEQUENCE[idx + 1]]


def is_valid_transition(current: DeliveryStatus, target: DeliveryStatus) -> bool:
    return target in next_valid_statuses(current)
