# API Spec & Contracts

All requests proxied via the `gateway-service` on port `8000`.

---

## 🔐 Auth Service APIs (`/api/v1/auth`)

### 1. Register User
- **URL**: `POST /api/v1/auth/register`
- **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "username": "user123",
    "password": "Password123!",
    "role": "customer"
  }
  ```
- **Response (201 Created)**:
  ```json
  {
    "user": {
      "id": "18f97a51-e77a-4c28-be9c-6a05b3806fb6",
      "email": "user@example.com",
      "username": "user123",
      "role": {
        "name": "customer",
        "description": "Standard customer account"
      },
      "is_active": true,
      "is_verified": false
    },
    "tokens": {
      "access_token": "eyJhbG...",
      "refresh_token": "eyJhbG...",
      "token_type": "Bearer",
      "expires_in": 900
    }
  }
  ```

### 2. Login User
- **URL**: `POST /api/v1/auth/login`
- **Request Body**:
  ```json
  {
    "email": "user@example.com",
    "password": "Password123!"
  }
  ```
- **Response (200 OK)**:
  ```json
  {
    "user": { ... },
    "tokens": {
      "access_token": "eyJhbG...",
      "refresh_token": "eyJhbG...",
      "token_type": "Bearer",
      "expires_in": 900
    }
  }
  ```

---

## 🛒 Product Service APIs (`/api/v1/products`)

### 1. List Products (Cached)
- **URL**: `GET /api/v1/products`
- **Parameters**:
  - `page`: Page index (default: `1`)
  - `page_size`: Count limit (default: `20`)
  - `category`: Category string (optional)
  - `q`: Search string (optional)
- **Response (200 OK)**:
  ```json
  {
    "items": [
      {
        "id": "3c907a71-d602-419b-ab95-3bcbe999cb51",
        "name": "Wireless Mouse",
        "price": 29.99,
        "stock": 100,
        "category": "electronics",
        "is_active": true
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20,
    "pages": 1
  }
  ```

---

## 📦 Order Service APIs (`/api/v1/orders`)

### 1. Create Order (Stateless Saga Trigger)
- **URL**: `POST /api/v1/orders`
- **Headers**:
  - `Authorization: Bearer <Access Token>`
- **Request Body**:
  ```json
  {
    "items": [
      {
        "product_id": "3c907a71-d602-419b-ab95-3bcbe999cb51",
        "product_name": "Wireless Mouse",
        "quantity": 2,
        "unit_price": 29.99
      }
    ],
    "shipping_address": {
      "street": "123 Main St",
      "city": "Seattle",
      "state": "WA",
      "zip_code": "98101"
    },
    "idempotency_key": "unique-uuid-token"
  }
  ```
- **Response (201 Created)**:
  ```json
  {
    "id": "7878a2e1-456b-4cde-a123-112233445566",
    "user_id": "18f97a51-e77a-4c28-be9c-6a05b3806fb6",
    "status": "PENDING",
    "total_amount": 59.98,
    "shipping_address": { ... },
    "saga_state": "STARTED"
  }
  ```
