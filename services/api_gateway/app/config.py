import os

AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth_service:8001")
MEDICINE_SERVICE_URL = os.getenv("MEDICINE_SERVICE_URL", "http://medicine_service:8002")
CART_SERVICE_URL = os.getenv("CART_SERVICE_URL", "http://cart_service:8003")
INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://inventory_service:8004")
ORDER_SERVICE_URL = os.getenv("ORDER_SERVICE_URL", "http://order_service:8005")
PRESCRIPTION_SERVICE_URL = os.getenv("PRESCRIPTION_SERVICE_URL", "http://prescription_service:8007")
PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment_service:8008")
DELIVERY_SERVICE_URL = os.getenv("DELIVERY_SERVICE_URL", "http://delivery_service:8009")
REDIS_URL = os.getenv("REDIS_URL", "redis://redis:6379/0")

# routing table: public path prefix -> upstream service base URL
ROUTE_TABLE = {
    "/api/v1/auth": AUTH_SERVICE_URL,
    "/api/v1/medicines": MEDICINE_SERVICE_URL,
    "/api/v1/cart": CART_SERVICE_URL,
    "/api/v1/inventory": INVENTORY_SERVICE_URL,
    "/api/v1/orders": ORDER_SERVICE_URL,
    "/api/v1/prescriptions": PRESCRIPTION_SERVICE_URL,
    "/api/v1/payments": PAYMENT_SERVICE_URL,
    "/api/v1/deliveries": DELIVERY_SERVICE_URL,
}

# Paths that don't require a valid access token to reach the upstream.
# The upstream service still enforces its own auth for anything sensitive;
# this list only controls whether the GATEWAY rejects the request early.
PUBLIC_PATH_PREFIXES = (
    "/api/v1/auth/register",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/medicines",  # catalogue browsing/search is public
)

RATE_LIMIT_PER_MINUTE = int(os.getenv("RATE_LIMIT_PER_MINUTE", "120"))
