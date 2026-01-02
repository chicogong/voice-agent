import speech_recognition as sr
from typing import Optional
import logging

logger = logging.getLogger(__name__)


class SpeechRecognitionService:
    """Service for converting speech to text."""

    def __init__(self):
        self.recognizer = sr.Recognizer()

    async def recognize_from_audio_file(self, audio_file_path: str) -> Optional[str]:
        """
        Recognize speech from an audio file.

        Args:
            audio_file_path: Path to the audio file

        Returns:
            Recognized text or None if recognition failed
        """
        try:
            with sr.AudioFile(audio_file_path) as source:
                audio_data = self.recognizer.record(source)
                text = self.recognizer.recognize_google(audio_data)
                logger.info(f"Recognized text: {text}")
                return text
        except sr.UnknownValueError:
            logger.error("Could not understand audio")
            return None
        except sr.RequestError as e:
            logger.error(f"Error with speech recognition service: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during speech recognition: {e}")
            return None

    async def recognize_from_audio_data(self, audio_bytes: bytes) -> Optional[str]:
        """
        Recognize speech from audio bytes.

        Args:
            audio_bytes: Raw audio data

        Returns:
            Recognized text or None if recognition failed
        """
        try:
            # Convert bytes to AudioData
            audio_data = sr.AudioData(audio_bytes, sample_rate=16000, sample_width=2)
            text = self.recognizer.recognize_google(audio_data)
            logger.info(f"Recognized text: {text}")
            return text
        except sr.UnknownValueError:
            logger.error("Could not understand audio")
            return None
        except sr.RequestError as e:
            logger.error(f"Error with speech recognition service: {e}")
            return None
        except Exception as e:
            logger.error(f"Unexpected error during speech recognition: {e}")
            return None


# Global instance
speech_recognition_service = SpeechRecognitionService()
