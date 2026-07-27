"""Async Kafka consumer base with DLQ support, tracing, and error handling."""
from __future__ import annotations

import asyncio
import json
import logging
from abc import ABC, abstractmethod
from typing import Any

from aiokafka import AIOKafkaConsumer, ConsumerRecord
from aiokafka.errors import KafkaError
from opentelemetry import trace
from opentelemetry.propagate import extract
from shopwave_shared.exceptions.base import MessageBrokerError

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


class BaseKafkaConsumer(ABC):
    """Abstract base for async Kafka consumers with DLQ + OTel tracing."""

    MAX_RETRIES = 3

    def __init__(
        self,
        bootstrap_servers: str,
        topics: list[str],
        group_id: str,
        dlq_producer: Any | None = None,
        auto_offset_reset: str = "earliest",
        enable_auto_commit: bool = False,
    ) -> None:
        self._bootstrap_servers = bootstrap_servers
        self._topics = topics
        self._group_id = group_id
        self._dlq_producer = dlq_producer
        self._auto_offset_reset = auto_offset_reset
        self._enable_auto_commit = enable_auto_commit
        self._consumer: AIOKafkaConsumer | None = None
        self._running = False

    async def start(self) -> None:
        self._consumer = AIOKafkaConsumer(
            *self._topics,
            bootstrap_servers=self._bootstrap_servers,
            group_id=self._group_id,
            auto_offset_reset=self._auto_offset_reset,
            enable_auto_commit=self._enable_auto_commit,
            value_deserializer=lambda v: json.loads(v.decode("utf-8")),
        )
        await self._consumer.start()
        self._running = True
        logger.info("Kafka consumer started", extra={"group_id": self._group_id, "topics": self._topics})

    async def stop(self) -> None:
        self._running = False
        if self._consumer:
            await self._consumer.stop()

    async def run(self) -> None:
        if not self._consumer:
            raise MessageBrokerError("Consumer not started.")
        while self._running:
            try:
                async for record in self._consumer:
                    await self._process_with_retry(record)
                    if not self._enable_auto_commit:
                        await self._consumer.commit()
            except KafkaError as exc:
                logger.error("Kafka consumer error", extra={"error": str(exc)})
                await asyncio.sleep(5)
            except asyncio.CancelledError:
                break

    async def _process_with_retry(self, record: ConsumerRecord) -> None:
        headers_dict = {k: v.decode("utf-8") for k, v in (record.headers or [])}
        ctx = extract(headers_dict)
        for attempt in range(1, self.MAX_RETRIES + 1):
            with tracer.start_as_current_span(
                f"kafka.consume {record.topic}", context=ctx, kind=trace.SpanKind.CONSUMER
            ) as span:
                span.set_attribute("messaging.system", "kafka")
                span.set_attribute("messaging.source", record.topic)
                try:
                    await self.handle_message(record.topic, record.value, headers_dict)
                    return
                except Exception as exc:  # noqa: BLE001
                    span.record_exception(exc)
                    if attempt < self.MAX_RETRIES:
                        await asyncio.sleep(2 ** attempt)
                    else:
                        await self._send_to_dlq(record, str(exc))

    async def _send_to_dlq(self, record: ConsumerRecord, error: str) -> None:
        if not self._dlq_producer:
            return
        dlq_topic = f"dlq.{record.topic}"
        dlq_payload = json.dumps({
            "original_topic": record.topic,
            "payload": record.value,
            "error": error,
        }).encode("utf-8")
        try:
            await self._dlq_producer._producer.send_and_wait(dlq_topic, value=dlq_payload)
        except Exception as exc:  # noqa: BLE001
            logger.critical("Failed to send to DLQ", extra={"error": str(exc)})

    @abstractmethod
    async def handle_message(self, topic: str, payload: dict[str, Any], headers: dict[str, str]) -> None:
        ...
