"""Unit tests for delivery status progression rules."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.logic import is_valid_transition, next_valid_statuses
from app.models import DeliveryStatus


def test_can_advance_one_step():
    assert is_valid_transition(DeliveryStatus.ORDER_CONFIRMED, DeliveryStatus.PREPARING)


def test_cannot_skip_steps():
    assert not is_valid_transition(DeliveryStatus.ORDER_CONFIRMED, DeliveryStatus.SHIPPED)


def test_cannot_go_backwards():
    assert not is_valid_transition(DeliveryStatus.SHIPPED, DeliveryStatus.PREPARING)


def test_delivered_has_no_next_status():
    assert next_valid_statuses(DeliveryStatus.DELIVERED) == []


def test_full_sequence_is_linear():
    sequence = [
        DeliveryStatus.ORDER_CONFIRMED, DeliveryStatus.PREPARING, DeliveryStatus.PACKED,
        DeliveryStatus.SHIPPED, DeliveryStatus.OUT_FOR_DELIVERY, DeliveryStatus.DELIVERED,
    ]
    for current, target in zip(sequence, sequence[1:]):
        assert is_valid_transition(current, target)
