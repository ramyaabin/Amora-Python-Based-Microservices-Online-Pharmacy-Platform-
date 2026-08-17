"""
PaymentProvider interface + MockPaymentProvider implementation.

    PaymentService
         |
         v
    PaymentProvider (interface)
         |
         v
    MockPaymentProvider (this file's real, active implementation)

A real provider (e.g. Stripe) would implement the same `PaymentProvider`
interface and be swapped in via `get_provider()` below - nothing in the
router or models would need to change. MockPaymentProvider never touches a
real payment network; it deterministically "declines" a small, documented
slice of amounts so the failure/refund paths are exercisable in tests and
demos without needing a flaky random failure rate.
"""
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ChargeResult:
    success: bool
    provider_reference: str
    failure_reason: str | None = None


class PaymentProvider(ABC):
    @abstractmethod
    async def charge(self, order_id: str, amount: float, currency: str) -> ChargeResult: ...

    @abstractmethod
    async def refund(self, provider_reference: str) -> ChargeResult: ...


class MockPaymentProvider(PaymentProvider):
    """
    Demo-only provider. Deterministically declines any charge for exactly
    $13.13 (an easy, memorable amount to trigger the failure path with) or
    any non-positive amount; everything else "succeeds" instantly.
    """

    DECLINE_AMOUNT = 13.13

    async def charge(self, order_id: str, amount: float, currency: str) -> ChargeResult:
        if amount <= 0:
            return ChargeResult(success=False, provider_reference="", failure_reason="invalid_amount")
        if round(float(amount), 2) == self.DECLINE_AMOUNT:
            return ChargeResult(success=False, provider_reference="", failure_reason="card_declined")
        return ChargeResult(success=True, provider_reference=f"mock_charge_{uuid.uuid4().hex[:16]}")

    async def refund(self, provider_reference: str) -> ChargeResult:
        if not provider_reference:
            return ChargeResult(success=False, provider_reference="", failure_reason="unknown_reference")
        return ChargeResult(success=True, provider_reference=f"mock_refund_{uuid.uuid4().hex[:16]}")


def get_provider() -> PaymentProvider:
    return MockPaymentProvider()
