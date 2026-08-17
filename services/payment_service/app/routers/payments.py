import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import Payment, PaymentStatus
from app.providers import get_provider
from app.schemas import ChargeRequest, RefundRequest, PaymentResponse
from shared.authentication import get_current_user, CurrentUser
from shared.events import publish_event
from shared.utilities import get_correlation_id

router = APIRouter(prefix="/api/v1/payments", tags=["payments"])
logger = logging.getLogger("payment_service")

PROVIDER_NAME = "mock"


@router.post("/charge", response_model=PaymentResponse)
async def charge(
    payload: ChargeRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    """
    Idempotent on order_id: a Payment row already exists for this order ->
    return it rather than double-charging on retry.
    """
    existing = (await db.execute(select(Payment).where(Payment.order_id == payload.order_id))).scalar_one_or_none()
    if existing:
        return existing

    provider = get_provider()
    result = await provider.charge(payload.order_id, payload.amount, payload.currency)

    payment = Payment(
        order_id=payload.order_id,
        user_id=current.id,
        amount=payload.amount,
        currency=payload.currency,
        status=PaymentStatus.SUCCEEDED if result.success else PaymentStatus.FAILED,
        provider=PROVIDER_NAME,
        provider_reference=result.provider_reference,
        failure_reason=result.failure_reason,
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    event_name = "payment.succeeded" if result.success else "payment.failed"
    try:
        await publish_event(
            event_name,
            {"order_id": payment.order_id, "payment_id": payment.id, "amount": float(payment.amount), "reason": result.failure_reason},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish %s event", event_name)

    return payment


@router.post("/refund", response_model=PaymentResponse)
async def refund(
    payload: RefundRequest,
    db: AsyncSession = Depends(get_db),
    current: CurrentUser = Depends(get_current_user),
):
    payment = (await db.execute(select(Payment).where(Payment.order_id == payload.order_id))).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No payment found for this order")
    if payment.status != PaymentStatus.SUCCEEDED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot refund a payment in status {payment.status.value}")

    provider = get_provider()
    result = await provider.refund(payment.provider_reference)
    if not result.success:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Refund failed at payment provider")

    payment.status = PaymentStatus.REFUNDED
    await db.commit()
    await db.refresh(payment)

    try:
        await publish_event(
            "payment.refunded",
            {"order_id": payment.order_id, "payment_id": payment.id, "amount": float(payment.amount)},
            correlation_id=get_correlation_id(),
        )
    except Exception:
        logger.exception("failed to publish payment.refunded event")

    return payment


@router.get("/{order_id}", response_model=PaymentResponse)
async def get_payment(order_id: str, db: AsyncSession = Depends(get_db), current: CurrentUser = Depends(get_current_user)):
    payment = (await db.execute(select(Payment).where(Payment.order_id == order_id))).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No payment found for this order")
    return payment
