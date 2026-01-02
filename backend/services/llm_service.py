from anthropic import Anthropic, AsyncAnthropic
from typing import List, Dict, AsyncGenerator
import logging
from backend.config import settings
import time

logger = logging.getLogger(__name__)


class LLMService:
    """Service for interacting with Large Language Models."""

    def __init__(self):
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self.max_tokens = settings.max_tokens
        self.temperature = settings.temperature

        if self.provider == "anthropic":
            self.client = AsyncAnthropic(api_key=settings.anthropic_api_key)
            self.sync_client = Anthropic(api_key=settings.anthropic_api_key)
        else:
            raise ValueError(f"Unsupported LLM provider: {self.provider}")

        # Metrics
        self.request_count = 0
        self.total_tokens = 0
        self.total_latency = 0.0

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = None,
        max_tokens: int = None
    ) -> str:
        """
        Send messages to the LLM and get a response.

        Args:
            messages: List of conversation messages
            temperature: Optional temperature override
            max_tokens: Optional max_tokens override

        Returns:
            The LLM's response text
        """
        start_time = time.time()

        try:
            if self.provider == "anthropic":
                response = await self.client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens or self.max_tokens,
                    temperature=temperature or self.temperature,
                    messages=messages
                )
                assistant_message = response.content[0].text

                # Update metrics
                self.request_count += 1
                self.total_tokens += response.usage.input_tokens + response.usage.output_tokens
                latency = time.time() - start_time
                self.total_latency += latency

                logger.info(
                    f"LLM request completed - "
                    f"tokens: {response.usage.input_tokens + response.usage.output_tokens}, "
                    f"latency: {latency:.2f}s"
                )

                return assistant_message

        except Exception as e:
            logger.error(f"Error during LLM chat: {e}", exc_info=True)
            raise

    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        temperature: float = None,
        max_tokens: int = None
    ) -> AsyncGenerator[str, None]:
        """
        Stream responses from the LLM.

        Args:
            messages: List of conversation messages
            temperature: Optional temperature override
            max_tokens: Optional max_tokens override

        Yields:
            Chunks of the LLM's response text
        """
        start_time = time.time()

        try:
            if self.provider == "anthropic":
                async with self.client.messages.stream(
                    model=self.model,
                    max_tokens=max_tokens or self.max_tokens,
                    temperature=temperature or self.temperature,
                    messages=messages
                ) as stream:
                    async for text in stream.text_stream:
                        yield text

                # Update metrics
                self.request_count += 1
                latency = time.time() - start_time
                self.total_latency += latency

                logger.info(f"LLM streaming request completed - latency: {latency:.2f}s")

        except Exception as e:
            logger.error(f"Error during LLM streaming chat: {e}", exc_info=True)
            raise

    def get_metrics(self) -> Dict:
        """Get service metrics."""
        avg_latency = self.total_latency / self.request_count if self.request_count > 0 else 0

        return {
            "request_count": self.request_count,
            "total_tokens": self.total_tokens,
            "avg_latency": round(avg_latency, 3),
            "avg_tokens_per_request": round(self.total_tokens / self.request_count, 2) if self.request_count > 0 else 0
        }

    async def health_check(self) -> bool:
        """Check if the LLM service is healthy."""
        try:
            # Simple ping test
            messages = [{"role": "user", "content": "ping"}]
            response = await self.chat(messages, max_tokens=10)
            return bool(response)
        except Exception as e:
            logger.error(f"LLM health check failed: {e}")
            return False


# Global instance
llm_service = LLMService()
