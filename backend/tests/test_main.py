import pytest
from fastapi.testclient import TestClient


def test_root_endpoint(test_client):
    """Test root endpoint returns API information."""
    response = test_client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "version" in data
    assert data["version"] == "2.0.0"


def test_health_endpoint(test_client):
    """Test health check endpoint."""
    response = test_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "services" in data


def test_metrics_endpoint(test_client):
    """Test metrics endpoint."""
    response = test_client.get("/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "session_manager" in data


@pytest.mark.asyncio
async def test_chat_endpoint(test_client, mock_llm_service):
    """Test chat endpoint."""
    response = test_client.post(
        "/chat",
        json={"message": "Hello"}
    )
    assert response.status_code == 200
    data = response.json()
    assert "response" in data
    assert "session_id" in data
    assert data["response"] == "Test response from AI"


@pytest.mark.asyncio
async def test_synthesize_endpoint(test_client, mock_tts_service):
    """Test TTS synthesis endpoint."""
    response = test_client.post(
        "/audio/synthesize",
        json={"text": "Hello world"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/mpeg"


def test_session_reset(test_client):
    """Test session reset endpoint."""
    response = test_client.post("/session/reset")
    assert response.status_code == 200
    data = response.json()
    assert "session_id" in data


def test_session_stats(test_client):
    """Test session stats endpoint."""
    response = test_client.get("/session/stats")
    assert response.status_code == 200
    data = response.json()
    assert "total_sessions" in data
