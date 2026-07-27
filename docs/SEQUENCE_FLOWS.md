# Sequence Flows & Saga Orchestration

## 🌀 Distributed Order Checkout Saga Flow

ShopWave uses an **Orchestration-based Saga** to manage distributed transactions across the Product (Inventory), Payment, and Order microservices, maintaining eventual consistency.

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant Gateway
    participant OrderSvc
    participant Kafka
    participant ProductSvc
    participant PaymentSvc
    participant NotificationSvc

    Client->>Gateway: POST /api/v1/orders (Items, Addr, Idempotency-Key)
    Gateway->>Gateway: Validate IP Rate Limit & JWT Token
    Gateway->>OrderSvc: Forward order request
    OrderSvc->>OrderSvc: Idempotency check. Persist Order status: PENDING, Saga: STARTED
    OrderSvc->>Kafka: Emit order.created event
    OrderSvc-->>Client: Returns order metadata (ID, Status: PENDING)

    %% Step 2: Inventory Reservation %%
    Kafka->>ProductSvc: Consume order.created event
    alt Stock Available
        ProductSvc->>ProductSvc: Deduct inventory stock
        ProductSvc->>Kafka: Emit product.inventory_reserved
    else Out of Stock
        ProductSvc->>Kafka: Emit product.inventory_reservation_failed (Reason)
    end

    %% Step 3: Saga Decision Loop %%
    Kafka->>OrderSvc: Consume reservation event
    alt inventory.reservation_failed
        OrderSvc->>OrderSvc: Update order status: CANCELLED, Saga: COMPENSATED
        OrderSvc->>NotificationSvc: WS push: Order failed due to stock out
    else inventory_reserved
        OrderSvc->>OrderSvc: Update Saga: INVENTORY_RESERVED
        OrderSvc->>Kafka: Emit payment.initiated (Order Total)
    end

    %% Step 4: Payment Charge %%
    Kafka->>PaymentSvc: Consume payment.initiated event
    PaymentSvc->>PaymentSvc: Stripe Mock charging validation (Idempotent)
    alt Charge Succeeded
        PaymentSvc->>Kafka: Emit payment.processed (Stripe Transaction ID)
    else Declined / Insufficient funds
        PaymentSvc->>Kafka: Emit payment.failed (Stripe Error)
    end

    %% Step 5: Finalize Order Saga %%
    Kafka->>OrderSvc: Consume payment event
    alt payment.failed
        OrderSvc->>OrderSvc: Update status: CANCELLED, Saga: COMPENSATED
        OrderSvc->>Kafka: Emit inventory.release event (Rollback inventory deduction)
        Kafka->>ProductSvc: Consume release event & increment back stock
        OrderSvc->>NotificationSvc: WS push: Payment failed. Order cancelled.
    else payment.processed
        OrderSvc->>OrderSvc: Update status: CONFIRMED, Saga: COMPLETED
        OrderSvc->>NotificationSvc: WS push: Order placed successfully!
    end
```

---

## 🔒 Authentication Flow (JWT public key verification)

To prevent querying the DB on every single downstream microservice request, the API Gateway uses high-performance cryptographic validation.

```mermaid
sequenceDiagram
    actor Client
    participant Gateway
    participant AuthSvc
    participant DB

    alt Startup Phase
        Gateway->>AuthSvc: GET /api/v1/auth/public-key
        AuthSvc-->>Gateway: RS256 Public Key PEM
    end

    Client->>Gateway: GET /api/v1/orders/1234 (Authorization: Bearer <Token>)
    Gateway->>Gateway: Decrypt JWT signature locally using Public Key
    Gateway->>Gateway: Extract sub (User ID), role, and email
    Gateway->>Gateway: Rate Limit validation with Redis
    Gateway->>Gateway: Inject headers X-User-ID, X-User-Role
    Gateway->>Gateway: Forward to order-service
    Note over Gateway,OrderSvc: No database query needed for authentication!
```
