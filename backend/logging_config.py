"""Structured logging configuration for ELK Stack."""

import logging
import sys
import json
from datetime import datetime
from typing import Any, Dict
from pythonjsonlogger import jsonlogger
from opentelemetry import trace

from backend.config import settings


class CustomJsonFormatter(jsonlogger.JsonFormatter):
    """Custom JSON formatter with additional context."""

    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]):
        """Add custom fields to log record."""
        super().add_fields(log_record, record, message_dict)

        # Add timestamp in ISO format
        log_record['timestamp'] = datetime.utcnow().isoformat()
        log_record['level'] = record.levelname
        log_record['logger'] = record.name

        # Add service information
        log_record['service'] = 'voice-agent'
        log_record['version'] = '2.1.0'
        log_record['environment'] = getattr(settings, 'environment', 'production')

        # Add trace context if available
        span = trace.get_current_span()
        if span and span.is_recording():
            ctx = span.get_span_context()
            log_record['trace_id'] = format(ctx.trace_id, '032x')
            log_record['span_id'] = format(ctx.span_id, '016x')
            log_record['trace_flags'] = ctx.trace_flags

        # Add request ID if available (from context)
        if hasattr(record, 'request_id'):
            log_record['request_id'] = record.request_id

        # Add user context if available
        if hasattr(record, 'user_id'):
            log_record['user_id'] = record.user_id

        if hasattr(record, 'session_id'):
            log_record['session_id'] = record.session_id

        # Add exception info
        if record.exc_info:
            log_record['exception'] = {
                'type': record.exc_info[0].__name__ if record.exc_info[0] else None,
                'message': str(record.exc_info[1]) if record.exc_info[1] else None,
            }


def setup_logging():
    """Configure structured logging for the application."""
    log_level = getattr(logging, settings.log_level.upper(), logging.INFO)
    log_format = settings.log_format

    # Create root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Create console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)

    if log_format == 'json':
        # JSON formatter for ELK Stack
        formatter = CustomJsonFormatter(
            '%(timestamp)s %(level)s %(name)s %(message)s',
            rename_fields={
                'levelname': 'level',
                'name': 'logger',
                'threadName': 'thread',
                'processName': 'process'
            }
        )
    else:
        # Text formatter for development
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # Configure third-party loggers
    logging.getLogger('uvicorn.access').setLevel(logging.WARNING)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('httpcore').setLevel(logging.WARNING)

    logger = logging.getLogger(__name__)
    logger.info(f"Logging configured - Level: {log_level}, Format: {log_format}")


class StructuredLogger:
    """Helper class for structured logging with context."""

    def __init__(self, name: str):
        self.logger = logging.getLogger(name)

    def _log_with_context(self, level: int, message: str, **context):
        """Log with additional context."""
        extra = {}
        for key, value in context.items():
            extra[key] = value

        self.logger.log(level, message, extra=extra)

    def debug(self, message: str, **context):
        """Log debug message with context."""
        self._log_with_context(logging.DEBUG, message, **context)

    def info(self, message: str, **context):
        """Log info message with context."""
        self._log_with_context(logging.INFO, message, **context)

    def warning(self, message: str, **context):
        """Log warning message with context."""
        self._log_with_context(logging.WARNING, message, **context)

    def error(self, message: str, **context):
        """Log error message with context."""
        self._log_with_context(logging.ERROR, message, **context)

    def critical(self, message: str, **context):
        """Log critical message with context."""
        self._log_with_context(logging.CRITICAL, message, **context)

    def log_request(self, method: str, path: str, status_code: int, duration: float, **context):
        """Log HTTP request with structured data."""
        self.info(
            f"{method} {path} - {status_code}",
            http_method=method,
            http_path=path,
            http_status=status_code,
            duration_ms=round(duration * 1000, 2),
            **context
        )

    def log_llm_request(self, model: str, tokens: int, duration: float, **context):
        """Log LLM request with structured data."""
        self.info(
            f"LLM request to {model}",
            llm_model=model,
            llm_tokens=tokens,
            duration_ms=round(duration * 1000, 2),
            **context
        )

    def log_error(self, error: Exception, **context):
        """Log error with full context and stack trace."""
        self.error(
            str(error),
            error_type=type(error).__name__,
            error_message=str(error),
            **context,
            exc_info=True
        )


# Example usage in application
def get_logger(name: str = None) -> StructuredLogger:
    """Get a structured logger instance."""
    return StructuredLogger(name or __name__)


# Logging middleware context
class LoggingContext:
    """Context manager for adding logging context."""

    def __init__(self, **context):
        self.context = context
        self._previous_factory = None

    def __enter__(self):
        """Add context to all logs."""
        old_factory = logging.getLogRecordFactory()

        def record_factory(*args, **kwargs):
            record = old_factory(*args, **kwargs)
            for key, value in self.context.items():
                setattr(record, key, value)
            return record

        logging.setLogRecordFactory(record_factory)
        self._previous_factory = old_factory
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        """Restore previous factory."""
        if self._previous_factory:
            logging.setLogRecordFactory(self._previous_factory)
