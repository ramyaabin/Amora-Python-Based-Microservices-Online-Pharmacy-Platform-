"""Unit tests for MockPaymentProvider's deterministic charge/refund logic."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.providers import MockPaymentProvider


def test_normal_charge_succeeds():
    provider = MockPaymentProvider()
    result = asyncio.run(provider.charge("order-1", 42.50, "USD"))
    assert result.success is True
    assert result.provider_reference.startswith("mock_charge_")


def test_decline_amount_fails():
    provider = MockPaymentProvider()
    result = asyncio.run(provider.charge("order-2", 13.13, "USD"))
    assert result.success is False
    assert result.failure_reason == "card_declined"


def test_non_positive_amount_fails():
    provider = MockPaymentProvider()
    result = asyncio.run(provider.charge("order-3", 0, "USD"))
    assert result.success is False
    assert result.failure_reason == "invalid_amount"


def test_refund_succeeds_with_valid_reference():
    provider = MockPaymentProvider()
    result = asyncio.run(provider.refund("mock_charge_abc123"))
    assert result.success is True
    assert result.provider_reference.startswith("mock_refund_")


def test_refund_fails_without_reference():
    provider = MockPaymentProvider()
    result = asyncio.run(provider.refund(""))
    assert result.success is False
