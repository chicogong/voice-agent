import pytest
from fastapi.testclient import TestClient
from unittest.mock import AsyncMock, MagicMock
import sys
from pathlib import Path

# Add backend to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend.main import app
from backend.session_manager import session_manager
from backend.services.llm_service import llm_service
from backend.services.tts_service import tts_service


@pytest.fixture
def test_client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
async def mock_llm_service():
    """Mock LLM service."""
    original_chat = llm_service.chat
    llm_service.chat = AsyncMock(return_value="Test response from AI")
    yield llm_service
    llm_service.chat = original_chat


@pytest.fixture
async def mock_tts_service():
    """Mock TTS service."""
    original_synthesize = tts_service.synthesize
    tts_service.synthesize = AsyncMock(return_value=b"fake audio data")
    yield tts_service
    tts_service.synthesize = original_synthesize


@pytest.fixture
async def test_session():
    """Create a test session."""
    session = await session_manager.create_session()
    yield session
    # Cleanup
    await session_manager.delete_session(session.session_id)


@pytest.fixture(autouse=True)
async def cleanup_sessions():
    """Cleanup sessions after each test."""
    yield
    # Clear all sessions
    session_manager.sessions.clear()
