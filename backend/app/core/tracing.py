"""OpenTelemetry tracing (Phase 8). Off unless OTEL_EXPORTER_OTLP_ENDPOINT is set.

Spans: one per HTTP request (kept open until a streamed reply finishes), one per chat turn,
LLM call and tool call. Spans carry metadata only (route, status, domain, provider,
model, tool name, outcome, token counts): never message text, tool arguments or other
personal data. The trace id is added to every log line of the request and returned in
the `traceparent`-compatible `X-Trace-ID` header for support requests.
"""

from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import context, trace
from opentelemetry.trace import Span, SpanKind, Status, StatusCode

from app.core.config import Settings
from app.core.logging import get_logger

log = get_logger(__name__)
tracer = trace.get_tracer("uap")
_enabled = False


def setup_tracing(settings: Settings) -> bool:
    """Install an OTLP exporter once. Returns whether tracing is on."""
    global _enabled
    if _enabled or not settings.otel_exporter_otlp_endpoint:
        return _enabled
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio

    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": settings.otel_service_name,
                "deployment.environment": settings.environment,
            }
        ),
        sampler=ParentBasedTraceIdRatio(settings.otel_sample_ratio),
    )
    endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/") + "/v1/traces"
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    trace.set_tracer_provider(provider)
    _enabled = True
    log.info("tracing_enabled", endpoint=endpoint, sample_ratio=settings.otel_sample_ratio)
    return True


def shutdown_tracing() -> None:
    provider = trace.get_tracer_provider()
    if hasattr(provider, "shutdown"):
        provider.shutdown()


def trace_id_of(span: Span) -> str | None:
    ctx = span.get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else None


def fail(span: Span, exc: BaseException | str) -> None:
    """Mark a span failed. Only the error type is recorded (messages may hold data)."""
    kind = exc if isinstance(exc, str) else type(exc).__name__
    span.set_status(Status(StatusCode.ERROR, kind))
    span.set_attribute("error.type", kind)


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Span]:
    with tracer.start_as_current_span(name, record_exception=False) as s:
        _set(s, attributes)
        try:
            yield s
        except BaseException as exc:
            fail(s, exc)
            raise


def _set(s: Span, attributes: dict[str, Any]) -> None:
    for key, value in attributes.items():
        if value is not None:
            s.set_attribute(key, value)


async def traced_stream(
    name: str,
    source: AsyncIterator[Any],
    on_event: Callable[[Span, Any], None] | None = None,
    *,
    attributes: dict[str, Any] | None = None,
    current: bool = False,
    kind: SpanKind = SpanKind.INTERNAL,
) -> AsyncIterator[Any]:
    """Keep a span open around an async stream. With `current`, spans started while the
    stream is consumed become its children."""
    s = tracer.start_span(name, kind=kind, record_exception=False)
    _set(s, attributes or {})
    token = context.attach(trace.set_span_in_context(s)) if current else None
    try:
        async for event in source:
            if on_event:
                on_event(s, event)
            yield event
    except BaseException as exc:
        fail(s, exc)
        raise
    finally:
        if token is not None:
            try:
                context.detach(token)
            except ValueError:  # generator closed from another context
                pass
        s.end()
