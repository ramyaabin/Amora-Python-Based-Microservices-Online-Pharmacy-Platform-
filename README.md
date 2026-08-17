# Amora — A Modern Python-First Microservices Online Pharmacy

Amora is a demo/portfolio pharmacy platform built as a **genuine microservices
system**, not a monolith wearing a microservices costume. Every service in
this repo has its own API, its own Postgres database, its own tests, and its
own Dockerfile, and communicates with the others only through REST or
asynchronous RabbitMQ events — never a shared database, never a
cross-service foreign key.

> ⚠️ **This is a portfolio project.** All medicines, prices, and stock levels
> are sample data. Payment is a mock provider — no real card is ever
> charged. Prescription approval is always a manual pharmacist decision;
> nothing here is AI-assisted or auto-approved.

---

## What's implemented

| Service | Tech | Owns |
|---|---|---|
| API Gateway | FastAPI | routing, JWT check, rate limiting, error normalization |
| Auth Service | FastAPI + Postgres | users, JWT issuing, roles |
| Medicine Service | FastAPI + Postgres | catalogue, search, 50 seeded demo medicines |
| Cart Service | FastAPI + Postgres | per-user cart |
| Inventory Service | FastAPI + Postgres | stock levels, reserve/release/confirm |
| Order Service | FastAPI + Postgres | orders, the full checkout saga |
| Prescription Service | FastAPI + Postgres + private volume | uploads, pharmacist review, audit trail |
| Payment Service | FastAPI + Postgres | mock charge/refund |
| Delivery Service | FastAPI + Postgres | shipment status timeline |
| Notification Service | FastAPI + RabbitMQ consumer | reacts to every domain event |
| Django + HTMX Web Frontend | Django | mobile-first UI, BFF over the Gateway |

Plus: shared libs (structured logging, correlation IDs, JWT, RabbitMQ
helpers), Docker Compose for all 17 containers, an idempotent DB bootstrap,
unit tests per service, a GitHub Actions CI pipeline, and optional
Kubernetes manifests.

### Deferred (see Roadmap)
Customer Service (saved addresses — deliveries currently use a placeholder
demo address), OpenTelemetry distributed tracing, an admin/pharmacist
dashboard beyond the review queue, contract/e2e test suites, and real
service-workload identity (mTLS) in place of the shared-secret service
token described below.

---

## System Architecture

```
Browser
   │
   ▼
Django + HTMX Web Frontend  (renders pages, holds JWT server-side in session)
   │  every call goes through the Gateway — never a service DB directly
   ▼
API Gateway (FastAPI)
   │  routing, JWT validation, correlation IDs, rate limiting, error normalization
   ├─────────┬──────────┬──────────┬──────────┬──────────────┬──────────┬──────────┐
   ▼         ▼          ▼          ▼          ▼              ▼          ▼          
 Auth     Medicine    Cart      Order     Inventory    Prescription  Payment   Delivery
   │         │          │          │          │              │          │          │
   ▼         ▼          ▼          ▼          ▼              ▼          ▼          ▼
auth_db  medicine_db cart_db   order_db  inventory_db  prescription_db payment_db delivery_db
                                                          (+ private file volume)

(separate Postgres databases, no cross-service FKs)

Order Service also calls Cart, Medicine, Inventory, Prescription, Payment,
and Delivery Services directly over REST — the synchronous leg of the
checkout saga. See "Checkout Saga" below.

Event side (RabbitMQ, topic exchange "amora.events"):

Auth ─────user.registered──────────▶ RabbitMQ ─▶ Notification Service
Medicine ─medicine.low_stock────────▶ RabbitMQ ─▶ Notification Service
Order ────order.created/confirmed/paid/cancelled/awaiting_prescription▶ RabbitMQ ─▶ Notification Service
Inventory ─inventory.reserved/released/confirmed/reservation_failed/low_stock▶ RabbitMQ ─▶ Notification Service
Prescription ─prescription.uploaded/approved/rejected/clarification_requested▶ RabbitMQ ─▶ Notification Service
                                                                          └────────────▶ Order Service worker
Payment ──payment.succeeded/failed/refunded▶ RabbitMQ ─▶ Notification Service
Delivery ─delivery.created/status_changed──▶ RabbitMQ ─▶ Notification Service
```

Order Service's `prescription.approved` / `prescription.rejected` bindings
are what let a pharmacist's decision (made independently, possibly minutes
or hours later) **resume** a paused order asynchronously — see below.

### Checkout Saga (full)

```
POST /api/v1/orders
     │
     ▼
1. Read the caller's cart (Cart Service)
     │
     ▼
2. Create Order + OrderItems, status = PENDING  ──▶ publish order.created
     │
     ▼
3. Reserve inventory (Inventory Service, row-locked, idempotent, all-or-nothing)
     │
     ├── failure ──▶ status = CANCELLED, publish order.cancelled  [END]
     │
     ▼ success
4. Does any line item require a prescription? (Medicine Service)
     │
     ├── no ────────────────────────────────────────────────┐
     │                                                       │
     ├── yes, customer has an APPROVED unclaimed             │
     │   prescription ─▶ link it, status = CONFIRMED ────────┤
     │                                                       │
     ├── yes, customer has an uploaded-but-undecided         │
     │   prescription ─▶ link it, status = PRESCRIPTION_REVIEW│
     │                    publish order.awaiting_prescription │
     │                    ── SAGA PAUSES HERE ──              │
     │                    (app/worker.py resumes it later,    │
     │                     see below)                    [END, for now]
     │                                                       │
     └── yes, nothing uploaded at all                        │
          ─▶ release inventory, status = CANCELLED       [END]│
                                                               │
                                                               ▼
5. Charge payment (Payment Service, idempotent on order_id)
     │
     ├── success ──▶ confirm inventory (permanently deducts stock)
     │               create delivery record
     │               status = PAID  ──▶ publish order.paid
     │               clear the cart
     │
     └── failure ──▶ release inventory (compensating action)
                     status = CANCELLED (reason=payment_declined)
                     publish order.cancelled
```

**Async resumption:** when a pharmacist approves or rejects a prescription
(independently, through the Prescription Service — possibly long after the
original checkout request has returned), Prescription Service publishes
`prescription.approved` / `prescription.rejected`. Order Service's
**separate worker process** (`app/worker.py`, its own container in
docker-compose: `order_worker`) consumes that event, finds the matching
`PRESCRIPTION_REVIEW` order by the `order_id` carried in the event payload,
and runs step 5 above — completing the saga with no browser request in
flight. This is a real asynchronous saga continuation, not a poll loop.

Because that worker has no live customer HTTP request to forward a bearer
token from, it authenticates its outbound calls with
`shared.authentication.create_service_token()` — a short-lived, ADMIN-role
JWT signed with the same secret every service already trusts. This is a
deliberately minimal stand-in for real workload identity (mTLS/SPIFFE) —
see Roadmap. It's never used to impersonate a customer's own "list my
records" endpoints; the async path only acts on the specific `order_id` /
`prescription_id` the event already told it about.

### Why microservices / FastAPI / Django / HTMX / PostgreSQL / database-per-service / RabbitMQ / Redis

(See inline comments throughout the codebase for service-specific
rationale.) In short: FastAPI for fast, self-documenting async APIs;
Django+HTMX for a server-rendered mobile-first frontend without a JS SPA;
Postgres per service for real transactional guarantees and zero implicit
coupling between services' data; RabbitMQ's topic exchange
(`amora.events`, routing keys like `order.created`, `inventory.reserved`)
for durable pub/sub fan-out with a dead-letter queue for poison messages;
Redis for the Gateway's rate limiter only — never a system of record.

### How authentication works
JWT access (30 min) + refresh (14 day) tokens issued only by Auth Service.
Roles: `CUSTOMER` (default, self-registerable), `PHARMACIST`/`ADMIN`
(provisioned out-of-band — see `auth_service/app/seed_staff.py`, never
self-assignable at signup). Every service independently validates the
token and derives identity from its `sub` claim — no service ever trusts a
client-supplied user id. See `shared/authentication/__init__.py`.

### How prescription security works
Uploads are MIME/size-validated, given a server-generated filename (never
derived from user input), and stored on a private Docker volume mounted
only into Prescription Service's own container — never under a path any
web server serves publicly. The only access route is an authenticated
`/download` endpoint gated to the file's owner or PHARMACIST/ADMIN. Every
state transition (upload, review start, approve/reject/clarify) appends an
immutable row to `prescription_audit_events` rather than overwriting
history. A `scan_upload()` stub in `app/storage.py` is the documented seam
for wiring in a real malware scanner.

### How failures are handled
- Gateway returns a normalized `{"error": {"code","message"}}` envelope and
  `502`/`503` rather than leaking raw connection errors.
- `shared/events/EventConsumer` retries a failed handler with backoff, then
  dead-letters the message (`<queue>.dlq`) instead of looping forever.
- Inventory's reserve/release/confirm are idempotent on `order_id` (safe to
  retry after a network blip between Order Service and Inventory Service).
- Payment's charge/refund are idempotent on `order_id`.
- Order Service's own saga uses compensating actions throughout: a failed
  reservation needs no compensation (nothing succeeded yet); a failed
  payment releases the reservation; a rejected prescription releases the
  reservation.
- The DB-bootstrap Job/service (`infrastructure/docker/bootstrap-databases.sh`)
  is idempotent and runs on every startup — adding a new service's database
  never requires a manual fix or a full volume wipe (see "Upgrading" below).

### How it scales
Every FastAPI service is stateless and horizontally scalable behind the
Gateway (K8s manifests set `replicas: 2` for the app services); Postgres is
the only stateful dependency per service. Correlation IDs
(`X-Correlation-ID`) are threaded through every hop — gateway → service →
downstream call → published event — so a single request/saga can be
followed across the whole system (OpenTelemetry wiring is the next step,
see Roadmap).

---

## Project Structure

```
amora/
├── frontend/                   Django + HTMX web app (BFF)
│   ├── catalogue/                home, search, medicine detail
│   ├── accounts/                 register/login/logout, stores role in session
│   ├── cart/                     HTMX cart fragments, checkout button
│   ├── orders/                   checkout trigger, order list/detail, cancel
│   └── prescriptions/            upload, my prescriptions, pharmacist review queue
│
├── services/
│   ├── api_gateway/             FastAPI — routing, auth check, rate limit
│   ├── auth_service/            FastAPI + Postgres — JWT issuing, seed_staff.py
│   ├── medicine_service/        FastAPI + Postgres — catalogue, search, seed_data.py
│   ├── cart_service/            FastAPI + Postgres — cart
│   ├── inventory_service/       FastAPI + Postgres — reserve/release/confirm, seed_inventory.py
│   ├── order_service/           FastAPI + Postgres — saga (app/main.py = HTTP, app/worker.py = async resume)
│   ├── prescription_service/    FastAPI + Postgres + private volume — upload, review, audit
│   ├── payment_service/         FastAPI + Postgres — PaymentProvider + MockPaymentProvider
│   ├── delivery_service/        FastAPI + Postgres — shipment timeline
│   └── notification_service/    FastAPI (health) + app/consumer.py (RabbitMQ worker)
│
├── shared/                      logging / events / authentication / utilities
│                                 (intentionally thin - no coupling between services)
│
├── infrastructure/
│   ├── docker/bootstrap-databases.sh   idempotent DB/user creation, runs every startup
│   ├── kubernetes/                     optional manifests (namespace, one Deployment+Service
│   │                                    per app service, Postgres/Redis/RabbitMQ, workers, PVC)
│   └── monitoring/                     reserved for OpenTelemetry/metrics (roadmap)
│
├── .github/workflows/ci.yml     lint → unit tests → Django check → build images → dependency scan
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## Running it locally

```bash
cp .env.example .env
docker compose up --build
```

> **Upgrading from an older version of this repo?** Nothing special needed —
> `db_bootstrap` runs on every `docker compose up` and idempotently creates
> any database/user that's missing, even on a pre-existing `postgres_data`
> volume. (Older versions of this repo used a `docker-entrypoint-initdb.d`
> script that only ran once ever, which is what caused this exact problem
> historically — that's been replaced.)

Seed data (first run only, in this order):

```bash
docker compose exec medicine_service python -m app.seed_data
docker compose exec inventory_service python -m app.seed_inventory
docker compose exec auth_service python -m app.seed_staff   # creates pharmacist@amora.test
```

- Web app: http://localhost:8080
- API Gateway: http://localhost:8000 (aggregate readiness: `/ready`)
- Per-service OpenAPI docs: `/docs` on ports 8001 (auth), 8002 (medicine),
  8003 (cart), 8004 (inventory), 8005 (order), 8007 (prescription), 8008
  (payment), 8009 (delivery)
- RabbitMQ management UI: http://localhost:15672 (user/pass from `.env`)

## Running the tests

Each service is independently testable — run per service, the same way CI does:

```bash
for svc in auth_service medicine_service cart_service inventory_service order_service prescription_service payment_service delivery_service; do
  (cd services/$svc && pip install -r requirements.txt pytest -q && PYTHONPATH=$(pwd)/../..:. pytest tests -q)
done
```

(Running two services' suites in one combined `pytest` invocation from the
repo root will collide, since each service has its own `app` package — that
mirrors how they're actually deployed: separate containers, separate
Python environments, never one shared process.)

---

## End-to-end verification (user → medicine → cart → order → inventory → events → notification)

All requests below go through the API Gateway (`localhost:8000`), exactly
as the frontend does.

```bash
# 0. Register + log in
curl -s -X POST localhost:8000/api/v1/auth/register -H "Content-Type: application/json" \
  -d '{"email":"demo@amora.test","password":"correct-horse-battery"}'

TOKENS=$(curl -s -X POST localhost:8000/api/v1/auth/login -H "Content-Type: application/json" \
  -d '{"email":"demo@amora.test","password":"correct-horse-battery"}')
ACCESS=$(echo "$TOKENS" | jq -r .access_token)

# 1. Pick a NON-prescription medicine (simplest full run end-to-end)
MEDICINE_ID=$(curl -s "localhost:8000/api/v1/medicines?prescription_required=false&page_size=1" | jq -r '.items[0].id')

# 2. Add to cart, then check out
curl -s -X POST localhost:8000/api/v1/cart/items -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" -d "{\"medicine_id\":\"$MEDICINE_ID\",\"quantity\":2}"

ORDER=$(curl -s -X POST localhost:8000/api/v1/orders -H "Authorization: Bearer $ACCESS")
echo "$ORDER" | jq '.status, .id'
ORDER_ID=$(echo "$ORDER" | jq -r .id)

# 3. Should already be PAID (no prescription needed, mock payment succeeds
#    for any amount except exactly $13.13)
curl -s "localhost:8000/api/v1/orders/$ORDER_ID" -H "Authorization: Bearer $ACCESS" | jq '.status'
curl -s "localhost:8000/api/v1/payments/$ORDER_ID" -H "Authorization: Bearer $ACCESS" | jq
curl -s "localhost:8000/api/v1/deliveries/order/$ORDER_ID" -H "Authorization: Bearer $ACCESS" | jq

# 4. Watch every event land
docker compose logs --tail=30 notification_worker
# expect: order.created, inventory.reserved, payment.succeeded, order.paid, delivery.created
```

**Exercise the prescription-gated path:**

```bash
RX_ID=$(curl -s "localhost:8000/api/v1/medicines?prescription_required=true&page_size=1" | jq -r '.items[0].id')
curl -s -X POST localhost:8000/api/v1/cart/items -H "Authorization: Bearer $ACCESS" \
  -H "Content-Type: application/json" -d "{\"medicine_id\":\"$RX_ID\",\"quantity\":1}"

# Upload a prescription first (any small PDF/JPG/PNG)
curl -s -X POST localhost:8000/api/v1/prescriptions/upload -H "Authorization: Bearer $ACCESS" \
  -F "file=@/path/to/some.pdf;type=application/pdf"

ORDER=$(curl -s -X POST localhost:8000/api/v1/orders -H "Authorization: Bearer $ACCESS")
echo "$ORDER" | jq '.status'   # PRESCRIPTION_REVIEW - saga is paused

# Log in as the pharmacist and approve it
PHARM=$(curl -s -X POST localhost:8000/api/v1/auth/login -H "Content-Type: application/json" \
  -d '{"email":"pharmacist@amora.test","password":"pharmacist-demo-pass"}')
PHARM_TOKEN=$(echo "$PHARM" | jq -r .access_token)

PENDING_ID=$(curl -s localhost:8000/api/v1/prescriptions -H "Authorization: Bearer $PHARM_TOKEN" | jq -r '.[0].id')
curl -s -X POST "localhost:8000/api/v1/prescriptions/$PENDING_ID/approve" -H "Authorization: Bearer $PHARM_TOKEN" \
  -H "Content-Type: application/json" -d '{"notes":"looks good"}'

# Give the order_worker a second to react to prescription.approved, then check
sleep 2
curl -s "localhost:8000/api/v1/orders/$(echo $ORDER | jq -r .id)" -H "Authorization: Bearer $ACCESS" | jq '.status'
# expect PAID - resumed asynchronously with no browser request involved
docker compose logs --tail=10 order_worker
```

**Exercise the failure paths:** order 99999 units of anything for an
`inventory.reservation_failed` → `CANCELLED`; or (harder to trigger via cart
totals, but directly via the Payment Service) charge exactly `$13.13` for a
`payment.failed` → inventory released → `CANCELLED`.

---

## Roadmap

1. **Customer Service** — saved addresses, replacing Delivery's current
   placeholder demo address.
2. **Observability** — OpenTelemetry tracing across the full saga (the
   correlation-id plumbing is already there), metrics endpoints, a fuller
   admin dashboard (orders/revenue/low-stock at a glance, not just the
   pharmacist review queue).
3. **Real workload identity** — replace `create_service_token()`'s
   shared-secret approach with mTLS or per-service credentials.
4. **Contract + end-to-end test suites** — the current tests are unit-level
   per service; a docker-compose-driven e2e suite exercising the full saga
   (including the async resumption path) is the natural next layer.
5. **CI/CD hardening** — the current pipeline builds images but doesn't
   push/deploy; wire it to a real registry + the K8s manifests once there's
   a target cluster.

Each phase lands as its own service (or a clearly-scoped addition to an
existing one) with its own database and tests — never folded in silently.
