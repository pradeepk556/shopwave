# Database Schema & Indexing Plan

Each microservice isolates its database schema logically. This directory maps out the tables, fields, and optimization indexes.

---

## 🔐 Auth Service Database Schema

Contains information about users, roles, and session refresh tokens.

```
                  ┌───────────────┐
                  │     roles     │
                  ├───────────────┤
                  │ PK  id (UUID) │
                  │     name      │◄──────┐
                  │     desc      │       │
                  └───────────────┘       │
                                          │
                  ┌───────────────┐       │
                  │     users     │       │
                  ├───────────────┤       │
                  │ PK  id (UUID) │       │
                  │     email     │       │
                  │     username  │       │
                  │     password  │       │
                  │ FK  role_id   ├───────┘
                  │     is_active │◄──────┐
                  └───────────────┘       │
                                          │
                  ┌───────────────┐       │
                  │refresh_tokens │       │
                  ├───────────────┤       │
                  │ PK  id (UUID) │       │
                  │ FK  user_id   ├───────┘
                  │     jti       │
                  │     is_revoked│
                  └───────────────┘
```

### Table Specifications:
- **`users`**:
  - `email` (VARCHAR 255), UNIQUE index, non-nullable.
  - `username` (VARCHAR 100), UNIQUE index, non-nullable.
  - `hashed_password` (VARCHAR 255), bcrypt.
- **`refresh_tokens`**:
  - `jti` (VARCHAR 255), UNIQUE index. Used for token rotation detection.

### Indexing:
- `idx_users_email_active`: Compound index on `(email, is_active)` to speed up login verification.
- `idx_refresh_tokens_jti`: Single column index on `jti` for fast token rotation checks.

---

## 🛒 Product Service Database Schema

Manages catalog metadata and inventory.

- **`products`**:
  - `id` (UUID), Primary Key.
  - `name` (VARCHAR 500), indexed.
  - `price` (DECIMAL 10,2), indexed. Used for sorting/filtering.
  - `stock` (INTEGER), current stock levels.
  - `category` (VARCHAR 200), indexed.
  - `vendor_id` (VARCHAR 255), indexed.

### Indexing:
- `idx_products_category_active`: Compound index on `(category, is_active)` to filter items.
- `idx_products_price`: Index on `price` to sort query results.

---

## 📦 Order Service Database Schema

Tracks user orders and transactions.

- **`orders`**:
  - `id` (UUID), Primary Key.
  - `user_id` (UUID), indexed.
  - `status` (VARCHAR 50), indexed. (PENDING, CONFIRMED, CANCELLED).
  - `total_amount` (DECIMAL 12,2).
  - `idempotency_key` (VARCHAR 255), UNIQUE. Prevents duplicate payments.
  - `saga_state` (VARCHAR 50), Tracks active saga states.
- **`order_line_items`**:
  - `id` (UUID), Primary Key.
  - `order_id` (UUID), Foreign Key to `orders`.
  - `product_id` (VARCHAR 255).
  - `quantity` (INTEGER).
  - `unit_price` (DECIMAL 10,2).

### Indexing:
- `idx_orders_user_status`: Compound index on `(user_id, status)` for user orders.
- `idx_orders_idempotency`: Unique index on `idempotency_key` for idempotency check speed.
