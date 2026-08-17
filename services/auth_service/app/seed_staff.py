"""
Creates a demo PHARMACIST account for local testing of the review workflow.
This is the "out-of-band staff provisioning" mentioned in the registration
endpoint's docstring - staff roles are never self-assignable at signup.

Run inside the container:
    python -m app.seed_staff

Demo credentials (clearly non-production, printed on creation):
    email:    pharmacist@amora.test
    password: pharmacist-demo-pass
"""
import asyncio

from sqlalchemy import select

from app.database import SessionLocal, init_models
from app.models import User
from shared.authentication import Role, hash_password

DEMO_EMAIL = "pharmacist@amora.test"
DEMO_PASSWORD = "pharmacist-demo-pass"


async def seed() -> None:
    await init_models()
    async with SessionLocal() as db:
        existing = (await db.execute(select(User).where(User.email == DEMO_EMAIL))).scalar_one_or_none()
        if existing:
            print(f"Demo pharmacist account already exists: {DEMO_EMAIL}")
            return
        db.add(
            User(
                email=DEMO_EMAIL,
                hashed_password=hash_password(DEMO_PASSWORD),
                role=Role.PHARMACIST,
                email_verified=True,
            )
        )
        await db.commit()
        print(f"Created demo pharmacist account: {DEMO_EMAIL} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(seed())
