"""
Bootstraps InventoryItem rows from the Medicine Service's current catalogue.

Run inside the container (after medicine_service has been seeded):
    python -m app.seed_inventory

This is a one-time migration step: Inventory Service reads Medicine
Service's stock_quantity for each medicine to initialize
available_quantity, then owns reservation/release/confirm independently
from that point on. It does NOT keep polling Medicine Service afterwards -
there is no foreign key or live coupling, just a one-off copy at bootstrap.
"""
import asyncio
import os

import httpx
from sqlalchemy import select

from app.database import SessionLocal, init_models
from app.models import InventoryItem

MEDICINE_SERVICE_URL = os.getenv("MEDICINE_SERVICE_URL", "http://medicine_service:8002")
PAGE_SIZE = 50


async def seed() -> None:
    await init_models()
    async with httpx.AsyncClient(timeout=10.0) as client:
        page = 1
        total_seeded = 0
        async with SessionLocal() as db:
            while True:
                resp = await client.get(
                    f"{MEDICINE_SERVICE_URL}/api/v1/medicines", params={"page": page, "page_size": PAGE_SIZE}
                )
                resp.raise_for_status()
                data = resp.json()
                items = data["items"]
                if not items:
                    break

                for medicine in items:
                    existing = (
                        await db.execute(select(InventoryItem).where(InventoryItem.medicine_id == medicine["id"]))
                    ).scalar_one_or_none()
                    if existing:
                        continue
                    db.add(InventoryItem(medicine_id=medicine["id"], available_quantity=medicine["stock_quantity"], reserved_quantity=0))
                    total_seeded += 1

                await db.commit()
                if page * PAGE_SIZE >= data["total"]:
                    break
                page += 1

        print(f"Seeded inventory for {total_seeded} medicines from Medicine Service.")


if __name__ == "__main__":
    asyncio.run(seed())
