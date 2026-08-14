# Amora-Python-Based-Microservices-Online-Pharmacy-Platform-
Amora is a personal Python project created to explore modern Python technologies and microservices architecture. It simulates an online pharmacy with medicine browsing, prescription uploads, orders, authentication, and delivery tracking while experimenting with FastAPI, databases, Docker, APIs, and scalable backend design.


## Project Proposal

### 1. Introduction

**Amora** is a personal software engineering project that I aim to develop as a learning, experimentation, and portfolio project. The primary goal is to explore modern Python technologies and gain practical experience in designing and developing a complete distributed application using a **microservices architecture**.

The project will simulate a modern online pharmacy platform where customers can browse medicines, search and filter products, upload prescriptions, manage their shopping cart, place orders, make demo payments, and track deliveries.

This project is not intended to operate as a real pharmacy or provide medical services. Instead, it will serve as a practical environment for experimenting with modern software engineering concepts and understanding how multiple independent services can work together to form a scalable application.

The project follows the principle of building a **Python-first application**, with the backend entirely developed using Python and the frontend also primarily based on Python technologies.

---

## 2. Project Aim

My aim with Amora is to **learn, explore, and experiment with modern Python technologies by developing a complete microservices-based application from the ground up**.

Rather than developing another traditional monolithic application, I want to understand how a distributed system can be designed using independently deployable services with their own responsibilities, APIs, databases, and communication mechanisms.

Through this project, I aim to gain practical experience in:

* Modern Python backend development
* FastAPI and Django
* Microservices architecture
* REST API development
* Asynchronous programming
* Event-driven architecture
* Database-per-service architecture
* Authentication and authorization
* Secure file handling
* Message brokers
* Distributed transactions and Saga patterns
* Docker and containerization
* Automated testing
* Observability and distributed tracing
* CI/CD
* Cloud-ready application design

The project will continuously evolve as I experiment with new Python libraries, frameworks, architectural patterns, and development practices.

---

## 3. Problem Statement

Traditional web applications are often developed as monolithic systems where the frontend, business logic, and database operations are tightly coupled. While this approach can be suitable for smaller applications, it provides limited practical experience with distributed systems and independent service development.

The purpose of Amora is to address this learning gap by designing the application as a collection of independent microservices.

Each service will have a clearly defined responsibility, its own persistence where appropriate, independent APIs, configuration, testing, and deployment boundaries.

The project will therefore provide a practical environment for understanding the challenges and benefits of microservices architecture.

---

## 4. Proposed Solution

Amora will be developed as a **Python-first microservices online pharmacy platform**.

The proposed system will contain a Django-based web frontend and multiple FastAPI-based backend services.

The frontend will use:

* Django
* Django Templates
* HTMX
* Tailwind CSS

The backend microservices will primarily use:

* Python 3.14+
* FastAPI
* Pydantic
* SQLAlchemy
* PostgreSQL
* Python async/await

The frontend will communicate with the backend through an **API Gateway**, while backend services will communicate using REST APIs and asynchronous events through RabbitMQ.

---

## 5. Proposed Architecture

The application will follow a true microservices architecture rather than a single monolithic application.

### High-Level Architecture

```text
                    ┌──────────────────────┐
                    │      Customer        │
                    │   Mobile / Browser   │
                    └──────────┬───────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │   Django Web App     │
                    │ Django + HTMX        │
                    └──────────┬───────────┘
                               │
                               ▼
                    ┌──────────────────────┐
                    │     API Gateway      │
                    │       FastAPI        │
                    └──────────┬───────────┘
                               │
          ┌────────────────────┼────────────────────┐
          │                    │                    │
          ▼                    ▼                    ▼
     Auth Service       Medicine Service       Customer Service
          │                    │                    │
          ▼                    ▼                    ▼
       Auth DB            Medicine DB          Customer DB

          │
          ├────────────── Cart Service
          │
          ├────────────── Inventory Service
          │
          ├────────────── Prescription Service
          │
          ├────────────── Order Service
          │
          ├────────────── Payment Service
          │
          ├────────────── Delivery Service
          │
          └────────────── Notification Service

                         │
                         ▼
                    ┌───────────┐
                    │ RabbitMQ  │
                    └───────────┘
```

Each service will own its data and communicate with other services through well-defined APIs and events.

---

## 6. Proposed Microservices

The initial architecture will contain the following services:

### API Gateway

The API Gateway will provide a single entry point for API requests.

Responsibilities will include:

* Request routing
* Authentication validation
* Rate limiting
* API versioning
* Request correlation IDs
* Error normalization
* Request logging

The gateway will not contain business logic belonging to individual services.

### Authentication Service

The Authentication Service will manage:

* Customer registration
* Login
* Logout
* Password hashing
* Password reset
* Email verification
* JWT access tokens
* Refresh tokens
* Role management

The main roles will be:

* Customer
* Pharmacist
* Administrator

### Customer Service

This service will manage customer-related information such as:

* Customer profiles
* Contact information
* Saved addresses
* Default address
* Customer preferences

### Medicine Service

The Medicine Service will manage the demo medicine catalogue.

It will provide:

* Medicine information
* Categories
* Manufacturers
* Product images
* Pricing
* Availability information
* Search
* Filtering

The project will contain **at least 50 demo medicines**, with sample product images and descriptions.

All medicine information will be clearly identified as demo/sample data.

### Inventory Service

Inventory will be maintained as a separate service rather than being combined with the Medicine Service.

It will manage:

* Stock levels
* Stock reservations
* Stock release
* Stock deduction
* Low-stock events

Database transactions and appropriate locking will be considered to prevent overselling.

### Cart Service

The Cart Service will manage:

* Creating carts
* Adding products
* Removing products
* Updating quantities
* Clearing carts
* Calculating subtotals

The Cart Service will not directly own medicine information.

### Prescription Service

The Prescription Service will manage prescription uploads and pharmacist review.

The workflow will include:

```text
Uploaded
    ↓
Pending Review
    ↓
Under Review
    ↓
Approved / Rejected / Requires Clarification
```

Supported demo file formats will include:

* PDF
* JPG
* JPEG
* PNG

Prescription files will be treated as private information and will not be publicly accessible.

The system will include validation for file size, MIME type, secure filenames, access control, and private storage.

### Pharmacist Review

Prescription approval will remain a **manual pharmacist workflow**.

A pharmacist will be able to:

* View pending prescriptions
* Securely access prescriptions
* Review requested medicines
* Approve prescriptions
* Reject prescriptions
* Request clarification
* Add notes
* Record review timestamps

Every review action will generate an audit event.

No AI-based automatic prescription approval will be implemented.

### Order Service

The Order Service will manage the complete order lifecycle.

Example statuses include:

```text
PENDING
PRESCRIPTION_REVIEW
CONFIRMED
PAYMENT_PENDING
PAID
PREPARING
SHIPPED
DELIVERED
CANCELLED
REFUNDED
```

The service will also store price snapshots for order items so that historical orders are not affected by future medicine price changes.

### Payment Service

The project will use a **mock payment provider** for demonstration purposes.

A payment-provider interface will be designed so that a real provider such as Stripe could potentially be integrated in the future.

No card numbers, CVV information, or complete payment credentials will be stored.

### Delivery Service

The Delivery Service will manage:

* Delivery addresses
* Shipments
* Tracking
* Delivery status

Customers will be able to view a delivery timeline.

### Notification Service

The Notification Service will handle:

* Email notifications
* Order notifications
* Prescription notifications
* Delivery notifications

It will consume events rather than being tightly coupled to every service.

---

## 7. Event-Driven Architecture

RabbitMQ will be used as the primary message broker.

Events may include:

```text
OrderCreated
PrescriptionUploaded
PrescriptionApproved
PrescriptionRejected
OrderShipped
OrderDelivered
```

For example:

```text
Order Service
      │
      │ OrderCreated
      ▼
   RabbitMQ
      │
      ├──► Notification Service
      ├──► Inventory Service
      └──► Other Consumers
```

The project will demonstrate how asynchronous communication can reduce coupling between services.

Sensitive prescription information will not be published directly to the message broker.

---

## 8. Checkout Saga

Because the project follows a distributed architecture, the checkout process will demonstrate a simplified **Saga pattern**.

The proposed workflow is:

```text
Create Order
     ↓
Reserve Inventory
     ↓
Check Prescription
     ↓
Process Payment
     ↓
Confirm Order
     ↓
Finalize Inventory
```

If a step fails, compensating actions will be used instead of distributed database transactions.

For example:

```text
Payment Failed
      ↓
Cancel Order
      ↓
Release Inventory
```

This will provide practical experience with distributed transaction management.

---

## 9. Database Architecture

Amora will follow the **database-per-service principle**.

Example:

```text
Auth Service          → auth_db
Customer Service      → customer_db
Medicine Service      → medicine_db
Inventory Service     → inventory_db
Cart Service          → cart_db
Prescription Service  → prescription_db
Order Service         → order_db
Payment Service       → payment_db
Delivery Service      → delivery_db
```

Services will not directly access another service's database.

Cross-service relationships will be handled using identifiers, APIs, and events rather than cross-database foreign keys.

---

## 10. Frontend Proposal

The frontend will be designed as a **mobile-first pharmacy web application**.

The objective is to make the web application feel similar to a modern mobile pharmacy application while avoiding a JavaScript SPA framework.

The frontend will use:

* Django
* Django Templates
* HTMX
* Tailwind CSS
* Minimal JavaScript where necessary

HTMX will be used for dynamic interactions such as:

* Medicine search
* Filtering
* Add to cart
* Quantity updates
* Cart updates
* Prescription status updates

The main navigation will include:

```text
Home | Categories | Search | Orders | Profile
```

---

## 11. Main Customer Features

The proposed customer experience will include:

* Registration and login
* Medicine browsing
* Medicine search
* Category filtering
* Product details
* Shopping cart
* Prescription upload
* Checkout
* Demo payment
* Order history
* Order tracking
* Delivery timeline
* Customer profile
* Saved addresses

---

## 12. Pharmacist and Admin Dashboard

A Django/HTMX-based staff dashboard will be developed for demonstration purposes.

The dashboard will provide access to:

* Medicines
* Inventory
* Orders
* Prescriptions
* Customers
* Payments
* Deliveries
* Audit logs

Example dashboard information:

```text
Orders Today
Pending Prescriptions
Total Customers
Low Stock
Revenue
```

Access will be protected using role-based authorization.

---

## 13. Security Objectives

Security will be an important part of the project.

The application will explore:

* JWT authentication
* Role-based authorization
* Secure password hashing
* CSRF protection
* XSS protection
* Secure cookies
* CORS configuration
* Rate limiting
* Secure file validation
* Private prescription storage
* Audit logging
* Secure headers
* Content Security Policy
* Environment-based secrets
* Correlation IDs

Credentials and secrets will never be committed to the Git repository.

---

## 14. Prescription Security

Because prescription documents can contain sensitive information, the project will specifically demonstrate secure file handling.

The system will implement:

* File-size validation
* MIME validation
* Secure filenames
* Private storage
* Access control
* Upload validation
* Malware-scanning integration interface

Prescription documents will never be exposed through a public media directory.

---

## 15. Redis

Redis will be introduced for appropriate distributed-system use cases such as:

* Caching
* Rate limiting
* Temporary state
* Idempotency keys

Redis will not be used as the permanent source of truth for orders or prescriptions.

---

## 16. Observability

The project will explore observability using structured logging, metrics, health checks, and OpenTelemetry.

Services will provide:

```text
/health
/ready
```

Structured logs will include information such as:

```text
request_id
correlation_id
service
timestamp
status
latency
```

Sensitive information such as passwords, payment credentials, and prescription contents will not be logged.

OpenTelemetry will be considered for distributed tracing so that a transaction can be followed across multiple services.

---

## 17. Testing Strategy

Testing will be implemented at multiple levels.

### Unit Testing

Business logic, validation, calculations, and status transitions will be tested independently.

### Integration Testing

The project will test:

* APIs
* Databases
* RabbitMQ
* Redis

### Contract Testing

Service API contracts will be tested to reduce the risk of breaking communication between services.

### End-to-End Testing

The complete customer journey will be tested:

```text
Register
   ↓
Login
   ↓
Browse Medicine
   ↓
Add to Cart
   ↓
Upload Prescription
   ↓
Pharmacist Approval
   ↓
Checkout
   ↓
Mock Payment
   ↓
Order Confirmation
   ↓
Delivery
```

The testing stack will include:

* pytest
* pytest-asyncio
* pytest-django

---

## 18. Containerization

Docker will be used to containerize the application services.

The proposed environment will contain containers for:

```text
Amora Web
API Gateway
Auth Service
Customer Service
Medicine Service
Inventory Service
Cart Service
Prescription Service
Order Service
Payment Service
Delivery Service
Notification Service
PostgreSQL
Redis
RabbitMQ
```

The goal is to make local development simple:

```bash
docker compose up --build
```

---

## 19. Kubernetes Readiness

Although Kubernetes will not be required for local development, the architecture will be designed with future Kubernetes deployment in mind.

Optional Kubernetes manifests may be created for:

* Namespace
* Services
* Deployments
* PostgreSQL
* Redis
* RabbitMQ
* Configuration
* Secrets

Docker Compose will remain the simplest method for local development.

---

## 20. CI/CD

GitHub Actions will be used to explore automated software delivery.

The proposed pipeline will be:

```text
Push
 ↓
Lint
 ↓
Type Checking
 ↓
Unit Tests
 ↓
Integration Tests
 ↓
Docker Build
 ↓
Security Scan
 ↓
Deploy-Ready
```

The development toolchain will include:

* Ruff
* pytest
* mypy
* Docker
* Dependency/security scanning

---

## 21. Proposed Technology Stack

| Area             | Technology              |
| ---------------- | ----------------------- |
| Primary Language | Python 3.14+            |
| Frontend         | Django                  |
| UI               | Django Templates + HTMX |
| Styling          | Tailwind CSS            |
| Microservices    | FastAPI                 |
| Validation       | Pydantic                |
| ORM              | SQLAlchemy              |
| Database         | PostgreSQL              |
| Cache            | Redis                   |
| Message Broker   | RabbitMQ                |
| Authentication   | JWT / OAuth2-compatible |
| Containerization | Docker                  |
| Orchestration    | Kubernetes-ready        |
| Testing          | pytest                  |
| Async Testing    | pytest-asyncio          |
| Django Testing   | pytest-django           |
| Linting          | Ruff                    |
| Type Checking    | mypy                    |
| Observability    | OpenTelemetry           |
| CI/CD            | GitHub Actions          |

---

## 22. Project Scope and Limitations

Amora is intentionally designed as a **portfolio and learning application**.

The project will not implement:

* Medical diagnosis
* Automated medical advice
* Automated prescription approval
* Medicine recommendations based on medical conditions
* Real patient medical information
* Real payment-card storage

All medicines, customers, prescriptions, orders, and payments used for demonstration will be sample/demo data.

The project is intended to demonstrate software engineering concepts rather than provide actual pharmaceutical services.

---

## 23. Expected Learning Outcomes

By developing Amora, I aim to gain practical understanding of how modern Python technologies can be combined to create a distributed application.

The project is expected to strengthen my skills in:

* Python backend engineering
* FastAPI
* Django
* HTMX
* REST API design
* Microservices
* Distributed systems
* PostgreSQL
* SQLAlchemy
* Pydantic
* RabbitMQ
* Redis
* Async programming
* Event-driven architecture
* Saga pattern
* API Gateway design
* JWT authentication
* Secure file handling
* Docker
* Kubernetes concepts
* Automated testing
* CI/CD
* Observability
* OpenTelemetry

---

## 24. Future Possibilities

As this is a personal experimentation project, the architecture will intentionally allow future extensions.

Possible future improvements include:

* Elasticsearch/OpenSearch for advanced search
* Real payment-provider integration
* Cloud deployment
* Kubernetes deployment
* Advanced monitoring dashboards
* Distributed tracing
* Additional event-driven workflows
* More sophisticated notification channels
* AI experimentation in non-medical areas such as product search or customer-support automation

Any future AI functionality will be designed carefully so that it does not perform medical diagnosis, medical advice, or automatic prescription approval.

---

## 25. Final Goal

The final goal of Amora is to create a **technically strong, visually polished, and genuinely distributed Python application** that demonstrates both software engineering and practical architectural knowledge.

I want this project to go beyond simply creating a functional online pharmacy interface. My aim is to understand what happens behind the application: how services communicate, how data is isolated, how asynchronous events are processed, how failures are handled, how authentication is propagated, how distributed workflows are coordinated, and how the system can be tested, monitored, and deployed.

Most importantly, Amora will be a **continuous personal learning project**. I intend to use it as a practical environment to try new Python technologies, experiment with modern architectural approaches, learn from implementation challenges, and continuously improve my software engineering skills.

The finished project should demonstrate my ability to design and develop a modern **Python-first microservices application** suitable for a portfolio targeting **Python Backend, Full-Stack, AI Engineering, and Software Engineering positions**.

#  Project Status & Implementation Note

**Amora is an actively developed, phased microservices project.**

The goal of this project is to build a production-inspired, Python-first online pharmacy platform while exploring modern software architecture, distributed systems, event-driven communication, and cloud-native development.

Because Amora is designed as a genuine microservices system, the platform is being implemented incrementally rather than generating all services as a single monolithic application or creating placeholder services that are not actually functional.

### Current Phase — Microservices Foundation

The current implementation provides a working foundation consisting of:

- **Django + HTMX** — Mobile-first web frontend
- **FastAPI API Gateway** — Central API entry point
- **Authentication Service** — Registration, login, JWT authentication, roles, and token management
- **Medicine Service** — Medicine catalogue, search, filtering, sorting, and 50 sample medicines
- **Cart Service** — Independent cart management and product integration
- **Notification Service** — Event-driven RabbitMQ consumer
- **PostgreSQL** — Independent persistence for individual services
- **Redis** — Caching/rate limiting infrastructure
- **RabbitMQ** — Asynchronous event-driven communication
- **Docker Compose** — Local multi-service orchestration

The current phase establishes the core architectural boundaries and communication patterns required for the remaining services.

###  Planned Development Phases

The following services are intentionally planned for subsequent development phases:

1. **Prescription Service**
   - Secure prescription upload
   - Prescription status management
   - Pharmacist review
   - Approval/rejection workflow
   - Audit history

2. **Inventory Service**
   - Stock management
   - Stock reservation
   - Stock release
   - Low-stock events

3. **Order Service**
   - Order creation
   - Order lifecycle
   - Order history
   - Checkout workflow

4. **Saga / Checkout Orchestration**
   - Inventory reservation
   - Prescription validation
   - Payment processing
   - Compensating transactions
   - Failure recovery

5. **Payment Service**
   - Mock payment provider
   - Payment lifecycle
   - Provider abstraction for future integration

6. **Delivery Service**
   - Shipment management
   - Delivery status
   - Tracking workflow

7. **Advanced Infrastructure**
   - OpenTelemetry distributed tracing
   - Advanced monitoring
   - CI/CD
   - Kubernetes deployment
   - Additional security and reliability mechanisms

### Architectural Principle

A key objective of Amora is to ensure that the application is a **genuine microservices system rather than a monolith presented as microservices**.

Each service is designed around a clear business responsibility, owns its data, and communicates with other services through defined APIs and asynchronous events where appropriate.

Services are therefore implemented and validated progressively before introducing additional distributed-system complexity.

### Development Philosophy

The project follows a **build → test → integrate → observe → extend** approach.

This allows each architectural layer to be implemented as a functional component while progressively evolving Amora toward a complete, scalable, event-driven online pharmacy platform.

All pharmacy products, customer information, prescriptions, payments, and transactions used during development are **demo/sample data**. The project is intended for educational, portfolio, and software-engineering demonstration purposes and does not provide medical diagnosis or automated medical advice.

## Implementation Status

| Component | Status |
|---|---|
| Django + HTMX Frontend |  Implemented |
| API Gateway |  Implemented |
| Authentication Service |  Implemented |
| Medicine Service |  Implemented |
| 50 Demo Medicines |  Implemented |
| Cart Service |  Implemented |
| RabbitMQ Event Infrastructure |  Implemented |
| Notification Service |  Implemented |
| Redis Infrastructure |  Implemented |
| Prescription Service |  Planned |
| Inventory Service |  Planned |
| Order Service |  Planned |
| Saga Checkout |  Planned |
| Payment Service |  Planned |
| Delivery Service |  Planned |
| OpenTelemetry |  Planned |
| Kubernetes |  Planned |
| CI/CD |  Planned |
