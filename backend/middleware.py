from fastapi import Request, HTTPException, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.middleware.cors import CORSMiddleware
import time
import uuid
import logging
from typing import Callable
from collections import defaultdict
from datetime import datetime, timedelta
import asyncio
from backend.config import settings

logger = logging.getLogger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Add unique request ID to each request."""

    async def dispatch(self, request: Request, call_next: Callable):
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id

        return response


class LoggingMiddleware(BaseHTTPMiddleware):
    """Log all requests with timing information."""

    async def dispatch(self, request: Request, call_next: Callable):
        start_time = time.time()
        request_id = getattr(request.state, 'request_id', 'unknown')

        logger.info(
            f"Request started - "
            f"id={request_id} "
            f"method={request.method} "
            f"path={request.url.path}"
        )

        try:
            response = await call_next(request)
            duration = time.time() - start_time

            logger.info(
                f"Request completed - "
                f"id={request_id} "
                f"status={response.status_code} "
                f"duration={duration:.3f}s"
            )

            response.headers["X-Process-Time"] = str(duration)
            return response

        except Exception as e:
            duration = time.time() - start_time
            logger.error(
                f"Request failed - "
                f"id={request_id} "
                f"duration={duration:.3f}s "
                f"error={str(e)}",
                exc_info=True
            )
            raise


class RateLimiter:
    """Simple in-memory rate limiter."""

    def __init__(self, requests_per_minute: int = 60, burst: int = 10):
        self.requests_per_minute = requests_per_minute
        self.burst = burst
        self.requests = defaultdict(list)
        self._lock = asyncio.Lock()

    async def is_allowed(self, identifier: str) -> tuple[bool, dict]:
        """
        Check if request is allowed.

        Returns:
            Tuple of (is_allowed, rate_limit_info)
        """
        async with self._lock:
            now = datetime.utcnow()
            window_start = now - timedelta(minutes=1)

            # Clean old requests
            if identifier in self.requests:
                self.requests[identifier] = [
                    req_time for req_time in self.requests[identifier]
                    if req_time > window_start
                ]

            request_count = len(self.requests[identifier])

            # Check burst limit
            if request_count >= self.burst:
                recent_requests = [
                    req_time for req_time in self.requests[identifier]
                    if req_time > now - timedelta(seconds=1)
                ]
                if len(recent_requests) >= self.burst:
                    return False, {
                        "limit": self.requests_per_minute,
                        "remaining": 0,
                        "reset": int((window_start + timedelta(minutes=1)).timestamp())
                    }

            # Check rate limit
            if request_count >= self.requests_per_minute:
                return False, {
                    "limit": self.requests_per_minute,
                    "remaining": 0,
                    "reset": int((window_start + timedelta(minutes=1)).timestamp())
                }

            # Allow request
            self.requests[identifier].append(now)

            return True, {
                "limit": self.requests_per_minute,
                "remaining": self.requests_per_minute - request_count - 1,
                "reset": int((window_start + timedelta(minutes=1)).timestamp())
            }


rate_limiter = RateLimiter(
    requests_per_minute=settings.rate_limit_requests,
    burst=settings.rate_limit_burst
) if settings.rate_limit_enabled else None


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limiting middleware."""

    async def dispatch(self, request: Request, call_next: Callable):
        if not settings.rate_limit_enabled or not rate_limiter:
            return await call_next(request)

        # Skip rate limiting for health checks
        if request.url.path in ["/health", "/metrics"]:
            return await call_next(request)

        # Use IP address as identifier (in production, use user ID or API key)
        identifier = request.client.host if request.client else "unknown"

        allowed, rate_info = await rate_limiter.is_allowed(identifier)

        if not allowed:
            logger.warning(f"Rate limit exceeded for {identifier}")
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "error": "Rate limit exceeded",
                    "limit": rate_info["limit"],
                    "reset": rate_info["reset"]
                },
                headers={
                    "X-RateLimit-Limit": str(rate_info["limit"]),
                    "X-RateLimit-Remaining": str(rate_info["remaining"]),
                    "X-RateLimit-Reset": str(rate_info["reset"]),
                    "Retry-After": "60"
                }
            )

        response = await call_next(request)

        # Add rate limit headers
        response.headers["X-RateLimit-Limit"] = str(rate_info["limit"])
        response.headers["X-RateLimit-Remaining"] = str(rate_info["remaining"])
        response.headers["X-RateLimit-Reset"] = str(rate_info["reset"])

        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security headers to responses."""

    async def dispatch(self, request: Request, call_next: Callable):
        response = await call_next(request)

        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """Global error handling middleware."""

    async def dispatch(self, request: Request, call_next: Callable):
        try:
            return await call_next(request)
        except HTTPException:
            raise
        except Exception as e:
            request_id = getattr(request.state, 'request_id', 'unknown')
            logger.error(
                f"Unhandled exception - "
                f"id={request_id} "
                f"error={str(e)}",
                exc_info=True
            )

            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "error": "Internal server error",
                    "request_id": request_id,
                    "message": str(e) if settings.debug else "An unexpected error occurred"
                }
            )
