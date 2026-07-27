"""Async Kafka producer with retry, tracing, and structured logging."""
from __future__ import annotations

import json
import logging
from typing import Any, Optional

from aiokafka import AIOKafkaProducer
from aiokafka.errors import KafkaError
from opentelemetry import trace
from opentelemetry.propagate import inject
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from shopwave_shared.events.schemas import BaseEvent
from shopwave_shared.exceptions.base import MessageBrokerError

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class KafkaProducerClient:
    """
    Production-grade async Kafka producer.
    - Retry with exponential backoff
    - OpenTelemetry trace context propagation
    - JSON serialization of Pydantic events
    - Idempotent delivery (enable_idempotence=True)
    """

    def __init__(
        self,
        bootstrap_servers: str,
        client_id: str,
        acks: str = "all",
        compression_type: str = "gzip",
        max_batch_size: int = 16384,
        linger_ms: int = 10,
    ) -> None:
        self._bootstrap_servers = bootstrap_servers
        self._client_id = client_id
        self._acks = acks
        self._compression_type = compression_type
        self._max_batch_size = max_batch_size
        self._linger_ms = linger_ms
        self._producer: Optional[AIOKafkaProducer] = None

    async def start(self) -> None:
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._bootstrap_servers,
            client_id=self._client_id,
            acks=self._acks,
            enable_idempotence=True,
            compression_type=self._compression_type,
            max_batch_size=self._max_batch_size,
            linger_ms=self._linger_ms,
            value_serializer=lambda v: json.dumps(v).encode("utf-8"),
            key_serializer=lambda k: k.encode("utf-8") if k else None,
        )
        await self._producer.start()
        logger.info("Kafka producer started", extra={"client_id": self._client_id})

    async def stop(self) -> None:
        if self._producer:
            await self._producer.stop()
            logger.info("Kafka producer stopped")

    @retry(
        retry=retry_if_exception_type(KafkaError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=0.5, max=10),
        reraise=True,
    )
    async def publish(
        self,
        topic: str,
        event: BaseEvent,
        key: Optional[str] = None,
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        """Publish a domain event to a Kafka topic with trace context injection."""
        if not self._producer:
            raise MessageBrokerError("Kafka producer not started.")

        # Inject trace context into headers for distributed tracing
        carrier: dict[str, str] = {}
        inject(carrier)
        kafka_headers = [
            (k, v.encode("utf-8")) for k, v in {**(headers or {}), **carrier}.items()
        ]

        with tracer.start_as_current_span(
            f"kafka.publish {topic}",
            kind=trace.SpanKind.PRODUCER,
        ) as span:
            span.set_attribute("messaging.system", "kafka")
            span.set_attribute("messaging.destination", topic)
            span.set_attribute("messaging.kafka.message_key", key or "")
            span.set_attribute("event.type", event.event_type)
            span.set_attribute("event.id", event.event_id)

            try:
                payload = event.model_dump(mode="json")
                await self._producer.send_and_wait(
                    topic,
                    value=payload,
                    key=key,
                    headers=kafka_headers,
                )
                logger.info(
                    "Event published",
                    extra={
                        "topic": topic,
                        "event_type": event.event_type,
                        "event_id": event.event_id,
                        "key": key,
                    },
                )
            except KafkaError as exc:
                span.record_exception(exc)
                logger.error(
                    "Failed to publish event",
                    extra={
                        "topic": topic,
                        "event_type": event.event_type,
                        "error": str(exc),
                    },
                )
                raise

    async def __aenter__(self) -> "KafkaProducerClient":
        await self.start()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.stop()
