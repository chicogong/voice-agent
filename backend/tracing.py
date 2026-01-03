"""OpenTelemetry distributed tracing configuration."""

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource, SERVICE_NAME, SERVICE_VERSION
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from opentelemetry.sdk.trace.sampling import ParentBasedTraceIdRatio
import logging

from backend.config import settings

logger = logging.getLogger(__name__)


class TracingManager:
    """Manage OpenTelemetry tracing setup."""

    def __init__(self):
        self.tracer_provider = None
        self.tracer = None
        self.enabled = getattr(settings, 'tracing_enabled', True)

    def setup_tracing(self, app=None):
        """Initialize OpenTelemetry tracing."""
        if not self.enabled:
            logger.info("Tracing disabled")
            return

        try:
            # Create resource with service information
            resource = Resource.create({
                SERVICE_NAME: "voice-agent",
                SERVICE_VERSION: "2.1.0",
                "deployment.environment": getattr(settings, 'environment', 'production'),
            })

            # Configure tracer provider with sampling
            # Sample 10% of traces in production to reduce overhead
            sampler = ParentBasedTraceIdRatio(0.1)

            self.tracer_provider = TracerProvider(
                resource=resource,
                sampler=sampler
            )

            # Configure OTLP exporter (sends to Jaeger/Tempo)
            otlp_exporter = OTLPSpanExporter(
                endpoint=getattr(settings, 'otlp_endpoint', 'http://localhost:4317'),
                insecure=True  # Use TLS in production
            )

            # Add batch processor for better performance
            span_processor = BatchSpanProcessor(otlp_exporter)
            self.tracer_provider.add_span_processor(span_processor)

            # Set global tracer provider
            trace.set_tracer_provider(self.tracer_provider)

            # Get tracer
            self.tracer = trace.get_tracer(__name__)

            # Auto-instrument FastAPI
            if app:
                FastAPIInstrumentor.instrument_app(app)
                logger.info("FastAPI instrumented with OpenTelemetry")

            # Auto-instrument HTTP clients
            HTTPXClientInstrumentor().instrument()
            logger.info("HTTPX instrumented with OpenTelemetry")

            # Auto-instrument Redis
            try:
                RedisInstrumentor().instrument()
                logger.info("Redis instrumented with OpenTelemetry")
            except Exception as e:
                logger.warning(f"Redis instrumentation failed: {e}")

            logger.info(f"OpenTelemetry tracing initialized (OTLP endpoint: {otlp_exporter._endpoint})")

        except Exception as e:
            logger.error(f"Failed to initialize tracing: {e}")
            self.enabled = False

    def shutdown(self):
        """Shutdown tracing gracefully."""
        if self.tracer_provider:
            self.tracer_provider.shutdown()
            logger.info("Tracing shutdown complete")

    def get_tracer(self):
        """Get the tracer instance."""
        return self.tracer or trace.get_tracer(__name__)


# Decorators for manual instrumentation
def trace_function(name: str = None):
    """Decorator to trace a function."""
    def decorator(func):
        from functools import wraps

        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            tracer = trace.get_tracer(__name__)
            span_name = name or f"{func.__module__}.{func.__name__}"

            with tracer.start_as_current_span(span_name) as span:
                try:
                    # Add function arguments as attributes
                    span.set_attribute("function.name", func.__name__)
                    if args:
                        span.set_attribute("function.args_count", len(args))
                    if kwargs:
                        span.set_attribute("function.kwargs_count", len(kwargs))

                    result = await func(*args, **kwargs)

                    span.set_attribute("function.status", "success")
                    return result

                except Exception as e:
                    span.set_attribute("function.status", "error")
                    span.set_attribute("error.type", type(e).__name__)
                    span.set_attribute("error.message", str(e))
                    span.record_exception(e)
                    raise

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            tracer = trace.get_tracer(__name__)
            span_name = name or f"{func.__module__}.{func.__name__}"

            with tracer.start_as_current_span(span_name) as span:
                try:
                    span.set_attribute("function.name", func.__name__)
                    if args:
                        span.set_attribute("function.args_count", len(args))
                    if kwargs:
                        span.set_attribute("function.kwargs_count", len(kwargs))

                    result = func(*args, **kwargs)

                    span.set_attribute("function.status", "success")
                    return result

                except Exception as e:
                    span.set_attribute("function.status", "error")
                    span.set_attribute("error.type", type(e).__name__)
                    span.set_attribute("error.message", str(e))
                    span.record_exception(e)
                    raise

        # Return appropriate wrapper based on function type
        import asyncio
        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        else:
            return sync_wrapper

    return decorator


def add_trace_context(span, context: dict):
    """Add custom context to current span."""
    if span and span.is_recording():
        for key, value in context.items():
            span.set_attribute(key, str(value))


# Global instance
tracing_manager = TracingManager()
