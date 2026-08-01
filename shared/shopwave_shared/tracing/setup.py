"""OpenTelemetry bootstrap for all ShopWave services."""
from __future__ import annotations

from contextlib import suppress

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

try:
    from opentelemetry.instrumentation.redis import RedisInstrumentor
except ImportError:
    RedisInstrumentor = None

try:
    from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
except ImportError:
    SQLAlchemyInstrumentor = None


def setup_tracing(service_name: str, otlp_endpoint: str, environment: str = "production") -> TracerProvider:
    """
    Bootstrap OpenTelemetry tracing.
    Call once at service startup before creating the FastAPI app.
    """
    resource = Resource.create({
        "service.name": service_name,
        "service.version": "1.0.0",
        "deployment.environment": environment,
    })

    provider = TracerProvider(resource=resource)
    exporter = OTLPSpanExporter(endpoint=otlp_endpoint, insecure=True)
    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    # Auto-instrument Redis if installed
    if RedisInstrumentor is not None:
        with suppress(Exception):
            RedisInstrumentor().instrument()

    # Auto-instrument SQLAlchemy if installed
    if SQLAlchemyInstrumentor is not None:
        with suppress(Exception):
            SQLAlchemyInstrumentor().instrument()

    return provider


def instrument_app(app: object) -> None:
    """Call after FastAPI app is created to add HTTP instrumentation."""
    FastAPIInstrumentor.instrument_app(app)  # type: ignore[arg-type]
