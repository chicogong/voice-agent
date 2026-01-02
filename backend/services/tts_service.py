from gtts import gTTS
import io
import logging
from backend.config import settings

logger = logging.getLogger(__name__)


class TTSService:
    """Service for converting text to speech."""

    def __init__(self):
        self.provider = settings.tts_provider
        self.language = settings.tts_language

    async def synthesize(self, text: str) -> bytes:
        """
        Convert text to speech audio.

        Args:
            text: The text to convert to speech

        Returns:
            Audio data as bytes
        """
        try:
            if self.provider == "gtts":
                tts = gTTS(text=text, lang=self.language, slow=False)
                audio_buffer = io.BytesIO()
                tts.write_to_fp(audio_buffer)
                audio_buffer.seek(0)
                audio_data = audio_buffer.read()
                logger.info(f"Generated speech for text: {text[:50]}...")
                return audio_data
            else:
                raise ValueError(f"Unsupported TTS provider: {self.provider}")

        except Exception as e:
            logger.error(f"Error during text-to-speech synthesis: {e}")
            raise

    async def synthesize_to_file(self, text: str, output_path: str):
        """
        Convert text to speech and save to file.

        Args:
            text: The text to convert to speech
            output_path: Path to save the audio file
        """
        try:
            if self.provider == "gtts":
                tts = gTTS(text=text, lang=self.language, slow=False)
                tts.save(output_path)
                logger.info(f"Saved speech to file: {output_path}")
            else:
                raise ValueError(f"Unsupported TTS provider: {self.provider}")

        except Exception as e:
            logger.error(f"Error saving text-to-speech to file: {e}")
            raise


# Global instance
tts_service = TTSService()
