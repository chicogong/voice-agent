import os
import uuid
from pathlib import Path
from fastapi import UploadFile, HTTPException, status
from backend.config import settings
import logging

logger = logging.getLogger(__name__)


class FileValidator:
    """Validator for uploaded files."""

    @staticmethod
    def validate_audio_file(file: UploadFile) -> None:
        """
        Validate uploaded audio file.

        Args:
            file: The uploaded file

        Raises:
            HTTPException: If validation fails
        """
        # Check file size
        if hasattr(file, 'size') and file.size:
            if file.size > settings.max_upload_size_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File size exceeds maximum allowed size of {settings.max_upload_size_mb}MB"
                )

        # Check filename
        if not file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Filename is required"
            )

        # Validate filename (prevent path traversal)
        if ".." in file.filename or "/" in file.filename or "\\" in file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid filename"
            )

        # Check file extension
        file_ext = Path(file.filename).suffix.lower().lstrip('.')
        if file_ext not in settings.allowed_audio_formats_list:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File type not allowed. Allowed types: {', '.join(settings.allowed_audio_formats_list)}"
            )

        # Check content type
        if file.content_type and not file.content_type.startswith('audio/'):
            logger.warning(f"Suspicious content type: {file.content_type}")

    @staticmethod
    def get_safe_temp_path(original_filename: str) -> str:
        """
        Generate a safe temporary file path.

        Args:
            original_filename: Original filename from upload

        Returns:
            Safe absolute path for temporary file
        """
        # Generate unique filename
        file_ext = Path(original_filename).suffix.lower()
        safe_filename = f"{uuid.uuid4()}{file_ext}"

        # Ensure upload directory exists
        settings.ensure_upload_dir()

        # Create safe absolute path
        temp_path = os.path.join(settings.upload_temp_dir, safe_filename)

        # Extra safety check
        if not os.path.abspath(temp_path).startswith(os.path.abspath(settings.upload_temp_dir)):
            raise ValueError("Path traversal detected")

        return temp_path


class InputSanitizer:
    """Sanitize user inputs."""

    @staticmethod
    def sanitize_text(text: str, max_length: int = 10000) -> str:
        """
        Sanitize text input.

        Args:
            text: Input text
            max_length: Maximum allowed length

        Returns:
            Sanitized text
        """
        if not text:
            raise ValueError("Text cannot be empty")

        # Remove null bytes
        text = text.replace('\x00', '')

        # Truncate if too long
        if len(text) > max_length:
            text = text[:max_length]
            logger.warning(f"Text truncated to {max_length} characters")

        # Strip whitespace
        text = text.strip()

        if not text:
            raise ValueError("Text cannot be empty after sanitization")

        return text

    @staticmethod
    def sanitize_session_id(session_id: str) -> str:
        """
        Validate and sanitize session ID.

        Args:
            session_id: Session ID to validate

        Returns:
            Sanitized session ID

        Raises:
            ValueError: If session ID is invalid
        """
        if not session_id:
            raise ValueError("Session ID cannot be empty")

        # Session IDs should be UUIDs
        try:
            uuid.UUID(session_id)
        except ValueError:
            raise ValueError("Invalid session ID format")

        return session_id


def cleanup_temp_file(file_path: str) -> None:
    """
    Safely remove a temporary file.

    Args:
        file_path: Path to temporary file
    """
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.debug(f"Cleaned up temporary file: {file_path}")
    except Exception as e:
        logger.error(f"Failed to clean up temporary file {file_path}: {e}")
