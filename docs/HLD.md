# High-Level Design (HLD)

## 🏗️ Architecture Overview

ShopWave uses a client-server architecture backed by microservices, stateless API gateways, message queues, and distributed caching layers.

```mermaid
graph TD
    User([User Browser]) -->|HTTPS / WSS| Nginx[NGINX Reverse Proxy]
    Nginx -->|Route Traffic /api| Gateway[API Gateway Service]
    Nginx -->|Route static files| Frontend[React SPA App]
    
    Gateway -->|Verify JWT / Rate Limit| RedisLimit[(Redis Rate Limit Bucket)]
    
    Gateway -->|Internal HTTP Proxy| Auth[Auth Service]
    Gateway -->|Internal HTTP Proxy| Users[User Service]
    Gateway -->|Internal HTTP Proxy| Products[Product Service]
    Gateway -->|Internal HTTP Proxy| Orders[Order Service]
    Gateway -->|Internal HTTP Proxy| Payments[Payment Service]
    Gateway -->|Internal HTTP Proxy| Notifications[Notification Service]
    
    %% Event Streaming %%
    Orders -->|Publish Event| Kafka{Kafka Event Bus}
    Payments -->|Publish Event| Kafka
    Products -->|Publish Event| Kafka
    Auth -->|Publish Event| Kafka
    
    Kafka -->|Consume Event| OrderSaga[Order Saga Consumer]
    Kafka -->|Consume Event| InventoryCons[Product Inventory Consumer]
    Kafka -->|Consume Event| PaymentCons[Payment Process Consumer]
    Kafka -->|Consume Event| NotificationCons[Notification Hub Consumer]
    
    %% Databases %%
    Auth -->|Logical Isolation| DB1[(PostgreSQL: Auth DB)]
    Users -->|Logical Isolation| DB2[(PostgreSQL: User DB)]
    Products -->|CQRS Read Cache| RedisCache[(Redis Catalog Cache)]
    Products -->|Logical Isolation| DB3[(PostgreSQL: Product DB)]
    Orders -->|Logical Isolation| DB4[(PostgreSQL: Order DB)]
    Payments -->|Logical Isolation| DB5[(PostgreSQL: Payment DB)]
    
    %% Observability %%
    Gateway & Auth & Users & Products & Orders & Payments & Notifications -->|OTLP Traces| OtelCol[OpenTelemetry Collector]
    OtelCol -->|Metrics Scrape| Prometheus[Prometheus]
    Prometheus -->|Data Source| Grafana[Grafana Dashboards]
```

---

## 📡 Service Communication Matrix

1. **Synchronous REST Calls**:
   - Clients send API requests to NGINX, which redirects to the `gateway-service` on port `8000`.
   - The Gateway intercepts the requests, checks the local public key cache (from `/api/v1/auth/public-key`) to verify JWT validity, validates IP rate limits with Redis, and proxies downstream request streams using `httpx`.

2. **Asynchronous Event-Driven Stream**:
   - Transactions requiring orchestration (like checkout reservations and payment charges) run asynchronously using Apache Kafka.
   - Separate message queues guarantee that slow services or payment gateway failures do not block checkout APIs.

3. **Real-time Push Notifications**:
   - Notification service handles open WebSocket channels (`/ws/notifications/{user_id}`).
   - When Kafka processes events like `payment.failed` or `order.shipped`, the notification consumer triggers WebSocket frame deliveries to active frontends.
