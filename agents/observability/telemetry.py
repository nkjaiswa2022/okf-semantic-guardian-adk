"""Structured JSON logging (structlog), Intent-vs.-Outcome auditing, and OpenTelemetry tracing.

All logs are emitted as structured JSON with automatic PII redaction before output.
Distributed traces use OpenTelemetry SDK with OTLP export in production and in-memory
span capture for automated verification in tests/CI.
"""

from __future__ import annotations

import logging
import sys
import time
from contextlib import contextmanager
from typing import Any, Iterator

import structlog
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode

from agents.config import DEFAULT_CONFIG

_TRACER_INITIALIZED = False
_IN_MEMORY_EXPORTER = InMemorySpanExporter()
_AUDIT_EVENTS: list[dict[str, Any]] = []


def _scrub_event_dict(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    """Structlog processor that redacts PII from all structured log fields."""
    from agents.plugins.guardrails import PIIScrubber

    return PIIScrubber.scrub_value(event_dict)


def _inject_otel_trace_context(_: Any, __: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    """Attach active OpenTelemetry trace_id and span_id to every JSON log entry."""
    span = trace.get_current_span()
    ctx = span.get_span_context() if span else None
    if ctx and ctx.is_valid:
        event_dict["trace_id"] = format(ctx.trace_id, "032x")
        event_dict["span_id"] = format(ctx.span_id, "016x")
    return event_dict


def configure_observability(
    service_name: str | None = None,
    enable_otlp: bool | None = None,
) -> structlog.stdlib.BoundLogger:
    """Initialize structlog JSON logging and OpenTelemetry TracerProvider."""
    global _TRACER_INITIALIZED

    svc = service_name or DEFAULT_CONFIG.otel_service_name
    if not _TRACER_INITIALIZED:
        resource = Resource.create({"service.name": svc, "service.version": "0.1.0"})
        provider = TracerProvider(resource=resource)
        # Always attach in-memory exporter for deterministic test & audit inspection
        provider.add_span_processor(SimpleSpanProcessor(_IN_MEMORY_EXPORTER))

        otlp_endpoint = DEFAULT_CONFIG.otel_exporter_endpoint
        if (enable_otlp is True or (enable_otlp is None and otlp_endpoint)) and otlp_endpoint:
            try:
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                    OTLPSpanExporter,
                )

                provider.add_span_processor(
                    BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint))
                )
            except Exception:
                pass

        trace.set_tracer_provider(provider)
        _TRACER_INITIALIZED = True

    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, DEFAULT_CONFIG.log_level.upper(), logging.INFO),
    )

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _inject_otel_trace_context,
            _scrub_event_dict,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, DEFAULT_CONFIG.log_level.upper(), logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )
    return structlog.get_logger(svc)


def get_tracer(name: str = "okf_semantic_guardian") -> trace.Tracer:
    """Return an OpenTelemetry Tracer, initializing the provider if needed."""
    if not _TRACER_INITIALIZED:
        configure_observability()
    return trace.get_tracer(name)


def get_recorded_spans() -> list[Any]:
    """Return spans captured by the in-memory OTel exporter (useful for evals/tests)."""
    return list(_IN_MEMORY_EXPORTER.get_finished_spans())


def clear_telemetry_buffers() -> None:
    """Reset in-memory spans and audit event logs between test runs."""
    _IN_MEMORY_EXPORTER.clear()
    _AUDIT_EVENTS.clear()


def get_audit_events() -> list[dict[str, Any]]:
    """Return recorded intent-vs-outcome audit records."""
    return list(_AUDIT_EVENTS)


@contextmanager
def traced_span(
    span_name: str,
    attributes: dict[str, Any] | None = None,
) -> Iterator[trace.Span]:
    """Context manager creating a PII-scrubbed OpenTelemetry span."""
    from agents.plugins.guardrails import PIIScrubber

    tracer = get_tracer()
    with tracer.start_as_current_span(span_name) as span:
        if attributes:
            for key, val in attributes.items():
                scrubbed = PIIScrubber.scrub_value(val)
                span.set_attribute(key, str(scrubbed))
        try:
            yield span
        except Exception as exc:
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            span.record_exception(exc)
            raise


def log_intended_action(
    agent_name: str,
    tool_name: str,
    intended_action: str,
    tool_args: dict[str, Any],
    session_id: str | None = None,
) -> dict[str, Any]:
    """Emit a structured JSON log recording the agent's intended action BEFORE tool execution."""
    from agents.plugins.guardrails import PIIScrubber

    logger = configure_observability()
    safe_args = PIIScrubber.scrub_value(tool_args)
    record = {
        "event_type": "intent",
        "agent_name": agent_name,
        "tool_name": tool_name,
        "intended_action": PIIScrubber.scrub_text(intended_action),
        "tool_args": safe_args,
        "session_id": session_id or "default",
        "timestamp_ms": int(time.time() * 1000),
    }
    _AUDIT_EVENTS.append(record)
    logger.info("tool.intent", **record)
    return record


def log_actual_outcome(
    agent_name: str,
    tool_name: str,
    intended_action: str,
    actual_outcome: str,
    status: str,
    latency_ms: float,
    session_id: str | None = None,
    error_code: str | None = None,
) -> dict[str, Any]:
    """Emit a structured JSON log comparing intended_action vs. actual_outcome AFTER tool execution."""
    from agents.plugins.guardrails import PIIScrubber

    logger = configure_observability()
    intent_outcome_match = status == "success"
    record = {
        "event_type": "outcome",
        "agent_name": agent_name,
        "tool_name": tool_name,
        "intended_action": PIIScrubber.scrub_text(intended_action),
        "actual_outcome": PIIScrubber.scrub_text(actual_outcome),
        "status": status,
        "intent_outcome_match": intent_outcome_match,
        "latency_ms": round(latency_ms, 2),
        "error_code": error_code,
        "session_id": session_id or "default",
        "timestamp_ms": int(time.time() * 1000),
    }
    _AUDIT_EVENTS.append(record)
    if status == "success":
        logger.info("tool.outcome", **record)
    else:
        logger.warning("tool.outcome", **record)
    return record
