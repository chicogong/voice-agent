from prometheus_client import Counter, Histogram, Gauge, Info
from functools import wraps
import time
import logging

logger = logging.getLogger(__name__)

# Request metrics
http_requests_total = Counter(
    'voice_agent_http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

http_request_duration_seconds = Histogram(
    'voice_agent_http_request_duration_seconds',
    'HTTP request latency',
    ['method', 'endpoint']
)

# Session metrics
active_sessions = Gauge(
    'voice_agent_active_sessions',
    'Number of active sessions'
)

session_messages = Histogram(
    'voice_agent_session_messages',
    'Number of messages per session'
)

# LLM metrics
llm_requests_total = Counter(
    'voice_agent_llm_requests_total',
    'Total LLM API requests',
    ['model', 'status']
)

llm_tokens_used = Counter(
    'voice_agent_llm_tokens_total',
    'Total LLM tokens consumed',
    ['model', 'type']  # type: input/output
)

llm_request_duration_seconds = Histogram(
    'voice_agent_llm_request_duration_seconds',
    'LLM API request duration',
    ['model']
)

# TTS metrics
tts_requests_total = Counter(
    'voice_agent_tts_requests_total',
    'Total TTS requests',
    ['cached']
)

tts_cache_hits = Counter(
    'voice_agent_tts_cache_hits_total',
    'TTS cache hits'
)

tts_cache_misses = Counter(
    'voice_agent_tts_cache_misses_total',
    'TTS cache misses'
)

# Error metrics
errors_total = Counter(
    'voice_agent_errors_total',
    'Total errors',
    ['type', 'endpoint']
)

# WebSocket metrics
websocket_connections = Gauge(
    'voice_agent_websocket_connections',
    'Active WebSocket connections'
)

websocket_messages_total = Counter(
    'voice_agent_websocket_messages_total',
    'Total WebSocket messages',
    ['direction', 'type']  # direction: inbound/outbound
)

# System info
app_info = Info(
    'voice_agent_app',
    'Voice Agent application info'
)

app_info.info({
    'version': '2.1.0',
    'python_version': '3.11'
})


def track_request_metrics(func):
    """Decorator to track HTTP request metrics."""
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        status = "success"

        try:
            result = await func(*args, **kwargs)
            return result
        except Exception as e:
            status = "error"
            errors_total.labels(
                type=type(e).__name__,
                endpoint=func.__name__
            ).inc()
            raise
        finally:
            duration = time.time() - start_time
            http_request_duration_seconds.labels(
                method="POST",  # Could be extracted from request
                endpoint=func.__name__
            ).observe(duration)
            http_requests_total.labels(
                method="POST",
                endpoint=func.__name__,
                status=status
            ).inc()

    return wrapper


def track_llm_metrics(model: str):
    """Decorator to track LLM metrics."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            start_time = time.time()
            status = "success"

            try:
                result = await func(*args, **kwargs)

                # Track tokens if available (this would need to be extracted from response)
                # llm_tokens_used.labels(model=model, type="input").inc(input_tokens)
                # llm_tokens_used.labels(model=model, type="output").inc(output_tokens)

                return result
            except Exception as e:
                status = "error"
                raise
            finally:
                duration = time.time() - start_time
                llm_request_duration_seconds.labels(model=model).observe(duration)
                llm_requests_total.labels(model=model, status=status).inc()

        return wrapper
    return decorator


class MetricsCollector:
    """Collect and export custom metrics."""

    @staticmethod
    def update_session_metrics(session_count: int, avg_messages: float):
        """Update session-related metrics."""
        active_sessions.set(session_count)
        if avg_messages > 0:
            session_messages.observe(avg_messages)

    @staticmethod
    def track_tts_request(is_cached: bool):
        """Track TTS request."""
        tts_requests_total.labels(cached=str(is_cached)).inc()
        if is_cached:
            tts_cache_hits.inc()
        else:
            tts_cache_misses.inc()

    @staticmethod
    def track_websocket_connection(delta: int):
        """Track WebSocket connection change (+1 or -1)."""
        if delta > 0:
            websocket_connections.inc()
        else:
            websocket_connections.dec()

    @staticmethod
    def track_websocket_message(direction: str, message_type: str):
        """Track WebSocket message."""
        websocket_messages_total.labels(
            direction=direction,
            type=message_type
        ).inc()

    @staticmethod
    def track_error(error_type: str, endpoint: str):
        """Track error occurrence."""
        errors_total.labels(type=error_type, endpoint=endpoint).inc()


metrics_collector = MetricsCollector()
