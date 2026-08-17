"""
Outbound client for the Cart Service to fetch product info from the
Medicine Service. Goes through the API Gateway's internal service URL
(direct service-to-service call, not through the public-facing route),
with a short timeout and simple retry since this is a synchronous,
user-facing lookup (add-to-cart must know the current price/stock).
"""
import os

import httpx
from fastapi import HTTPException, status

from shared.utilities import propagated_headers

MEDICINE_SERVICE_URL = os.getenv("MEDICINE_SERVICE_URL", "http://medicine_service:8002")


async def fetch_medicine(medicine_id: str) -> dict:
    async with httpx.AsyncClient(timeout=3.0) as client:
        last_exc = None
        for attempt in range(2):
            try:
                resp = await client.get(
                    f"{MEDICINE_SERVICE_URL}/api/v1/medicines/{medicine_id}",
                    headers=propagated_headers(),
                )
                if resp.status_code == 404:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Medicine not found")
                resp.raise_for_status()
                return resp.json()
            except httpx.HTTPError as exc:
                last_exc = exc
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Medicine service unavailable"
        ) from last_exc
