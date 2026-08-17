"""
Outbound clients for the Order Service's checkout saga:
  - Cart Service:         read the customer's cart, then clear it once the
                          order is created. Uses the REAL customer bearer
                          token (forwarded) because Cart Service's endpoints
                          are scoped to "the calling user's own cart" -
                          a service-account token would fetch a different
                          (nonexistent) cart.
  - Medicine Service:     look up prescription_required per line item.
  - Inventory Service:    reserve/release/confirm stock for the order.
  - Prescription Service: find/link the customer's uploaded prescription
                          during the synchronous create_order request (uses
                          the real customer token, since /prescriptions/mine
                          is scoped to "my own prescriptions").
  - Payment Service:      charge/refund.
  - Delivery Service:     create the delivery record once payment succeeds.

Inventory/Payment/Delivery calls accept whichever bearer token is passed in -
during the synchronous request path that's the real customer's token
(forwarded, same pattern as Cart); during the ASYNC saga continuation (after
an async pharmacist approval/rejection, run by app/worker.py with no HTTP
request in flight) it's shared.authentication.create_service_token(), since
those endpoints only need *a* valid identity, not "the calling user's own X".
"""
import os

import httpx
from fastapi import HTTPException, status

from shared.utilities import propagated_headers

CART_SERVICE_URL = os.getenv("CART_SERVICE_URL", "http://cart_service:8003")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://inventory_service:8004")
MEDICINE_SERVICE_URL = os.getenv("MEDICINE_SERVICE_URL", "http://medicine_service:8002")
PRESCRIPTION_SERVICE_URL = os.getenv("PRESCRIPTION_SERVICE_URL", "http://prescription_service:8007")
PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment_service:8008")
DELIVERY_SERVICE_URL = os.getenv("DELIVERY_SERVICE_URL", "http://delivery_service:8009")

_TIMEOUT = 5.0


def _auth_headers(bearer_token: str) -> dict[str, str]:
    return {**propagated_headers(), "Authorization": f"Bearer {bearer_token}"}


async def fetch_cart(bearer_token: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.get(f"{CART_SERVICE_URL}/api/v1/cart", headers=_auth_headers(bearer_token))
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Cart service unavailable"
            ) from exc


async def clear_cart(bearer_token: str) -> None:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.delete(f"{CART_SERVICE_URL}/api/v1/cart", headers=_auth_headers(bearer_token))
            resp.raise_for_status()
        except httpx.HTTPError:
            # Non-fatal: the order is already created/reserved by this point.
            # An abandoned-cart cleanup job would be the production-grade fix.
            pass


async def clear_cart_for_user(user_id: str, service_bearer_token: str) -> None:
    """Used only by the async saga-continuation worker (app/worker.py),
    which has no live customer request to forward a real bearer token from -
    see cart_service's /cart/internal/{user_id} endpoint docstring."""
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.delete(
                f"{CART_SERVICE_URL}/api/v1/cart/internal/{user_id}", headers=_auth_headers(service_bearer_token)
            )
            resp.raise_for_status()
        except httpx.HTTPError:
            pass


async def fetch_medicine_prescription_flags(medicine_ids: list[str]) -> dict[str, bool]:
    """Returns {medicine_id: prescription_required}. Public endpoint, no auth needed."""
    flags: dict[str, bool] = {}
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        for medicine_id in set(medicine_ids):
            try:
                resp = await client.get(f"{MEDICINE_SERVICE_URL}/api/v1/medicines/{medicine_id}")
                resp.raise_for_status()
                flags[medicine_id] = bool(resp.json().get("prescription_required", False))
            except httpx.HTTPError as exc:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Medicine service unavailable"
                ) from exc
    return flags


async def reserve_inventory(order_id: str, items: list[dict], bearer_token: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                f"{INVENTORY_SERVICE_URL}/api/v1/inventory/reserve",
                json={"order_id": order_id, "items": items},
                headers=_auth_headers(bearer_token),
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Inventory service unavailable"
            ) from exc


async def release_inventory(order_id: str, bearer_token: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                f"{INVENTORY_SERVICE_URL}/api/v1/inventory/release",
                json={"order_id": order_id},
                headers=_auth_headers(bearer_token),
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Inventory service unavailable"
            ) from exc


async def confirm_inventory(order_id: str, bearer_token: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                f"{INVENTORY_SERVICE_URL}/api/v1/inventory/confirm",
                json={"order_id": order_id},
                headers=_auth_headers(bearer_token),
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Inventory service unavailable"
            ) from exc


async def fetch_unclaimed_prescriptions(bearer_token: str) -> list[dict]:
    """The customer's own prescriptions that aren't linked to an order yet."""
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.get(f"{PRESCRIPTION_SERVICE_URL}/api/v1/prescriptions/mine", headers=_auth_headers(bearer_token))
            resp.raise_for_status()
            return [p for p in resp.json() if p.get("order_id") is None]
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Prescription service unavailable"
            ) from exc


async def link_prescription_to_order(prescription_id: str, order_id: str, bearer_token: str) -> None:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                f"{PRESCRIPTION_SERVICE_URL}/api/v1/prescriptions/{prescription_id}/link-order",
                json={"order_id": order_id},
                headers=_auth_headers(bearer_token),
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Prescription service unavailable"
            ) from exc


async def charge_payment(order_id: str, amount: float, bearer_token: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                f"{PAYMENT_SERVICE_URL}/api/v1/payments/charge",
                json={"order_id": order_id, "amount": amount, "currency": "USD"},
                headers=_auth_headers(bearer_token),
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Payment service unavailable"
            ) from exc


async def create_delivery(order_id: str, address_line: str, bearer_token: str) -> dict:
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        try:
            resp = await client.post(
                f"{DELIVERY_SERVICE_URL}/api/v1/deliveries",
                json={"order_id": order_id, "address_line": address_line},
                headers=_auth_headers(bearer_token),
            )
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Delivery service unavailable"
            ) from exc
