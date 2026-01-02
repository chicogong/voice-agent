import httpx
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
    before_sleep_log
)
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class HTTPClientManager:
    """Singleton HTTP client with connection pooling and retry logic."""

    _instance: Optional['HTTPClientManager'] = None
    _client: Optional[httpx.AsyncClient] = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    async def get_client(self) -> httpx.AsyncClient:
        """Get or create the shared HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                limits=httpx.Limits(
                    max_keepalive_connections=20,
                    max_connections=100,
                    keepalive_expiry=30.0
                ),
                timeout=httpx.Timeout(
                    timeout=30.0,
                    connect=5.0,
                    read=30.0,
                    write=10.0
                ),
                http2=True,  # Enable HTTP/2
                follow_redirects=True
            )
            logger.info("Created new HTTP client with connection pooling")
        return self._client

    async def close(self):
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            logger.info("HTTP client closed")

    @retry(
        retry=retry_if_exception_type((httpx.RequestError, httpx.TimeoutException)),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        stop=stop_after_attempt(3),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True
    )
    async def request_with_retry(
        self,
        method: str,
        url: str,
        **kwargs
    ) -> httpx.Response:
        """Make HTTP request with automatic retry."""
        client = await self.get_client()
        logger.debug(f"Making {method} request to {url}")
        response = await client.request(method, url, **kwargs)
        response.raise_for_status()
        return response


# Global instance
http_client_manager = HTTPClientManager()
