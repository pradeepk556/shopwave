"""Domain event schemas — Pydantic v2 models for all Kafka messages."""
from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


# ─── Base Event ────────────────────────────────────────────────────────────────

class BaseEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    event_type: str
    version: str = "1.0"
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    correlation_id: Optional[str] = None
    source_service: str

    class Config:
        use_enum_values = True


# ─── Enums ─────────────────────────────────────────────────────────────────────

class OrderStatus(str, Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    PROCESSING = "PROCESSING"
    SHIPPED = "SHIPPED"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"
    REFUNDED = "REFUNDED"


class PaymentStatus(str, Enum):
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REFUNDED = "REFUNDED"


class NotificationType(str, Enum):
    ORDER_CREATED = "ORDER_CREATED"
    ORDER_CONFIRMED = "ORDER_CONFIRMED"
    ORDER_SHIPPED = "ORDER_SHIPPED"
    ORDER_DELIVERED = "ORDER_DELIVERED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    PAYMENT_SUCCESS = "PAYMENT_SUCCESS"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    ACCOUNT_CREATED = "ACCOUNT_CREATED"
    PASSWORD_RESET = "PASSWORD_RESET"


# ─── Auth Events ───────────────────────────────────────────────────────────────

class UserRegisteredEvent(BaseEvent):
    event_type: str = "user.registered"
    source_service: str = "auth-service"
    user_id: str
    email: str
    username: str
    role: str


class UserLoggedInEvent(BaseEvent):
    event_type: str = "user.logged_in"
    source_service: str = "auth-service"
    user_id: str
    email: str
    ip_address: Optional[str] = None


# ─── User Events ───────────────────────────────────────────────────────────────

class UserProfileUpdatedEvent(BaseEvent):
    event_type: str = "user.profile_updated"
    source_service: str = "user-service"
    user_id: str
    updated_fields: list[str]


# ─── Product Events ────────────────────────────────────────────────────────────

class ProductCreatedEvent(BaseEvent):
    event_type: str = "product.created"
    source_service: str = "product-service"
    product_id: str
    name: str
    price: Decimal
    stock: int
    vendor_id: str


class InventoryUpdatedEvent(BaseEvent):
    event_type: str = "product.inventory_updated"
    source_service: str = "product-service"
    product_id: str
    previous_stock: int
    new_stock: int
    reason: str  # "sale", "restock", "correction"


class InventoryReservedEvent(BaseEvent):
    event_type: str = "product.inventory_reserved"
    source_service: str = "product-service"
    order_id: str
    items: list[dict[str, Any]]  # [{product_id, quantity}]
    reservation_id: str


class InventoryReservationFailedEvent(BaseEvent):
    event_type: str = "product.inventory_reservation_failed"
    source_service: str = "product-service"
    order_id: str
    reason: str
    failed_items: list[dict[str, Any]]


class InventoryReleasedEvent(BaseEvent):
    event_type: str = "product.inventory_released"
    source_service: str = "product-service"
    order_id: str
    reservation_id: str


# ─── Order Events ──────────────────────────────────────────────────────────────

class OrderItem(BaseModel):
    product_id: str
    product_name: str
    quantity: int
    unit_price: Decimal
    total_price: Decimal


class OrderCreatedEvent(BaseEvent):
    event_type: str = "order.created"
    source_service: str = "order-service"
    order_id: str
    user_id: str
    items: list[OrderItem]
    total_amount: Decimal
    shipping_address: dict[str, Any]
    idempotency_key: str


class OrderConfirmedEvent(BaseEvent):
    event_type: str = "order.confirmed"
    source_service: str = "order-service"
    order_id: str
    user_id: str
    items: list[OrderItem]
    total_amount: Decimal


class OrderCancelledEvent(BaseEvent):
    event_type: str = "order.cancelled"
    source_service: str = "order-service"
    order_id: str
    user_id: str
    reason: str
    compensation_step: Optional[str] = None  # saga compensation


class OrderShippedEvent(BaseEvent):
    event_type: str = "order.shipped"
    source_service: str = "order-service"
    order_id: str
    user_id: str
    tracking_number: str
    estimated_delivery: Optional[datetime] = None


class OrderDeliveredEvent(BaseEvent):
    event_type: str = "order.delivered"
    source_service: str = "order-service"
    order_id: str
    user_id: str


# ─── Payment Events ────────────────────────────────────────────────────────────

class PaymentInitiatedEvent(BaseEvent):
    event_type: str = "payment.initiated"
    source_service: str = "payment-service"
    payment_id: str
    order_id: str
    user_id: str
    amount: Decimal
    currency: str = "USD"
    idempotency_key: str


class PaymentProcessedEvent(BaseEvent):
    event_type: str = "payment.processed"
    source_service: str = "payment-service"
    payment_id: str
    order_id: str
    user_id: str
    amount: Decimal
    currency: str = "USD"
    provider_transaction_id: str


class PaymentFailedEvent(BaseEvent):
    event_type: str = "payment.failed"
    source_service: str = "payment-service"
    payment_id: str
    order_id: str
    user_id: str
    amount: Decimal
    reason: str
    error_code: Optional[str] = None


class PaymentRefundedEvent(BaseEvent):
    event_type: str = "payment.refunded"
    source_service: str = "payment-service"
    payment_id: str
    order_id: str
    user_id: str
    refund_amount: Decimal
    reason: str


# ─── Notification Events ───────────────────────────────────────────────────────

class NotificationRequestedEvent(BaseEvent):
    event_type: str = "notification.requested"
    source_service: str = "order-service"
    user_id: str
    notification_type: NotificationType
    channels: list[str]  # ["email", "push", "websocket"]
    payload: dict[str, Any]


# ─── Kafka Topics ──────────────────────────────────────────────────────────────

class KafkaTopics:
    # Auth
    USER_EVENTS = "user.events"

    # Products
    PRODUCT_EVENTS = "product.events"
    INVENTORY_EVENTS = "inventory.events"

    # Orders
    ORDER_EVENTS = "order.events"

    # Payments
    PAYMENT_EVENTS = "payment.events"

    # Notifications
    NOTIFICATION_EVENTS = "notification.events"

    # Dead Letter Queues
    DLQ_ORDER = "dlq.order.events"
    DLQ_PAYMENT = "dlq.payment.events"
    DLQ_INVENTORY = "dlq.inventory.events"
    DLQ_NOTIFICATION = "dlq.notification.events"
