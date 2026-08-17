from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.database import init_models
from app.routers.payments import router as payments_router
from shared.logging import configure_logging
from shared.utilities import CorrelationIdMiddleware

SERVICE_NAME = "payment_service"
logger = configure_logging(SERVICE_NAME)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_models()
    logger.info("payment_service started")
    yield
    logger.info("payment_service shutting down")


app = FastAPI(title="Amora Payment Service", version="1.0.0", lifespan=lifespan)
app.add_middleware(CorrelationIdMiddleware, service_name=SERVICE_NAME)
app.include_router(payments_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/ready")
async def ready():
    return {"status": "ready", "service": SERVICE_NAME}
