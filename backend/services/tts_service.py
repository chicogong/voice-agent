from gtts import gTTS
import io
import logging
import hashlib
from typing import Optional, Dict
from backend.config import settings
import time
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class TTSCache:
    """Simple in-memory cache for TTS results."""

    def __init__(self, ttl: int = 3600):
        self.cache: Dict[str, tuple[bytes, datetime]] = {}
        self.ttl = timedelta(seconds=ttl)
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> Optional[bytes]:
        """Get cached audio data."""
        if key in self.cache:
            audio_data, timestamp = self.cache[key]
            if datetime.utcnow() - timestamp < self.ttl:
                self.hits += 1
                logger.debug(f"TTS cache hit for key: {key[:16]}...")
                return audio_data
            else:
                # Expired
                del self.cache[key]

        self.misses += 1
        return None

    def set(self, key: str, audio_data: bytes):
        """Cache audio data."""
        self.cache[key] = (audio_data, datetime.utcnow())
        logger.debug(f"TTS cache set for key: {key[:16]}...")

    def clear(self):
        """Clear all cached data."""
        self.cache.clear()
        logger.info("TTS cache cleared")

    def get_stats(self) -> Dict:
        """Get cache statistics."""
        total_requests = self.hits + self.misses
        hit_rate = (self.hits / total_requests * 100) if total_requests > 0 else 0

        return {
            "cache_size": len(self.cache),
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(hit_rate, 2)
        }


class TTSService:
    """Service for converting text to speech with caching."""

    def __init__(self):
        self.provider = settings.tts_provider
        self.language = settings.tts_language
        self.cache_enabled = settings.tts_cache_enabled
        self.cache = TTSCache(ttl=settings.tts_cache_ttl) if self.cache_enabled else None

        # Metrics
        self.request_count = 0
        self.total_latency = 0.0

    def _get_cache_key(self, text: str, language: str) -> str:
        """Generate cache key for text and language."""
        content = f"{text}:{language}"
        return hashlib.sha256(content.encode()).hexdigest()

    async def synthesize(self, text: str, language: Optional[str] = None) -> bytes:
        """
        Convert text to speech audio.

        Args:
            text: The text to convert to speech
            language: Optional language override

        Returns:
            Audio data as bytes
        """
        start_time = time.time()
        lang = language or self.language

        try:
            # Check cache
            if self.cache_enabled and self.cache:
                cache_key = self._get_cache_key(text, lang)
                cached_audio = self.cache.get(cache_key)
                if cached_audio:
                    logger.info(f"Returning cached TTS for text: {text[:50]}...")
                    return cached_audio

            # Generate new audio
            if self.provider == "gtts":
                tts = gTTS(text=text, lang=lang, slow=False)
                audio_buffer = io.BytesIO()
                tts.write_to_fp(audio_buffer)
                audio_buffer.seek(0)
                audio_data = audio_buffer.read()

                # Cache the result
                if self.cache_enabled and self.cache:
                    cache_key = self._get_cache_key(text, lang)
                    self.cache.set(cache_key, audio_data)

                # Update metrics
                self.request_count += 1
                latency = time.time() - start_time
                self.total_latency += latency

                logger.info(
                    f"Generated speech for text: {text[:50]}... "
                    f"(latency: {latency:.2f}s)"
                )

                return audio_data
            else:
                raise ValueError(f"Unsupported TTS provider: {self.provider}")

        except Exception as e:
            logger.error(f"Error during text-to-speech synthesis: {e}", exc_info=True)
            raise

    async def synthesize_to_file(self, text: str, output_path: str, language: Optional[str] = None):
        """
        Convert text to speech and save to file.

        Args:
            text: The text to convert to speech
            output_path: Path to save the audio file
            language: Optional language override
        """
        try:
            audio_data = await self.synthesize(text, language)
            with open(output_path, 'wb') as f:
                f.write(audio_data)
            logger.info(f"Saved speech to file: {output_path}")

        except Exception as e:
            logger.error(f"Error saving text-to-speech to file: {e}", exc_info=True)
            raise

    def get_metrics(self) -> Dict:
        """Get service metrics."""
        avg_latency = self.total_latency / self.request_count if self.request_count > 0 else 0

        metrics = {
            "request_count": self.request_count,
            "avg_latency": round(avg_latency, 3)
        }

        if self.cache_enabled and self.cache:
            metrics["cache_stats"] = self.cache.get_stats()

        return metrics

    async def health_check(self) -> bool:
        """Check if the TTS service is healthy."""
        try:
            # Simple test
            audio = await self.synthesize("test", language="en")
            return len(audio) > 0
        except Exception as e:
            logger.error(f"TTS health check failed: {e}")
            return False


# Global instance
tts_service = TTSService()
