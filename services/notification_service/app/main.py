"""Small FastAPI app exposing /health and /ready for the Notification Service.
The actual event consumption runs in a separate process (see consumer.py /
Dockerfile), consistent with running the consumer as an independent worker."""
from fastapi import FastAPI

from shared.logging import configure_logging
from shared.utilities import CorrelationIdMiddleware

SERVICE_NAME = "notification_service"
logger = configure_logging(SERVICE_NAME)

app = FastAPI(title="Amora Notification Service", version="1.0.0")
app.add_middleware(CorrelationIdMiddleware, service_name=SERVICE_NAME)


@app.get("/health")
async def health():
    return {"status": "ok", "service": SERVICE_NAME}


@app.get("/ready")
async def ready():
    return {"status": "ready", "service": SERVICE_NAME}
