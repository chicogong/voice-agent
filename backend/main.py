from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException, Request, status
from fastapi.responses import Response, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import logging
import json
import sys
from pathlib import Path
from contextlib import asynccontextmanager
from datetime import datetime
from typing import AsyncGenerator

# Add backend directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.config import settings
from backend.models import (
    ChatRequest, ChatResponse, TTSRequest,
    AudioUploadResponse, HealthResponse, MessageRole
)
from backend.services.speech_recognition import speech_recognition_service
from backend.services.llm_service import llm_service
from backend.services.tts_service import tts_service
from backend.session_manager import session_manager
from backend.security import FileValidator, InputSanitizer, cleanup_temp_file
from backend.middleware import (
    RequestIDMiddleware, LoggingMiddleware,
    RateLimitMiddleware, SecurityHeadersMiddleware,
    ErrorHandlingMiddleware
)
from backend.logging_config import setup_logging, get_logger
from backend.tracing import tracing_manager
from backend.observability import metrics

# Configure structured logging for observability
setup_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    logger.info("Starting Voice Agent application...")

    # Initialize OpenTelemetry tracing
    if getattr(settings, 'tracing_enabled', False):
        tracing_manager.setup_tracing(app)
        logger.info("OpenTelemetry tracing initialized")

    # Start session cleanup task
    await session_manager.start_cleanup_task()

    logger.info("Application started successfully",
                service="voice-agent",
                version="2.1.0",
                tracing_enabled=getattr(settings, 'tracing_enabled', False))
    yield

    # Cleanup on shutdown
    logger.info("Shutting down application...")
    await session_manager.stop_cleanup_task()

    # Shutdown tracing
    if getattr(settings, 'tracing_enabled', False):
        tracing_manager.shutdown()
        logger.info("OpenTelemetry tracing shutdown")

    logger.info("Application shut down successfully")


# Create FastAPI app
app = FastAPI(
    title="Voice Agent API",
    description="AI-powered voice agent with speech recognition and synthesis",
    version="2.1.0",
    lifespan=lifespan
)

# Add middleware (order matters!)
app.add_middleware(ErrorHandlingMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(LoggingMiddleware)
app.add_middleware(RequestIDMiddleware)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files
static_path = Path(__file__).parent.parent / "frontend"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Voice Agent API",
        "version": "2.1.0",
        "status": "operational",
        "endpoints": {
            "/health": "GET - Health check",
            "/metrics": "GET - Service metrics",
            "/chat": "POST - Send text message to AI",
            "/chat/stream": "POST - Stream AI responses",
            "/audio/upload": "POST - Upload audio for speech recognition",
            "/audio/synthesize": "POST - Convert text to speech",
            "/session/reset": "POST - Reset conversation history",
            "/session/stats": "GET - Get session statistics",
            "/ws": "WebSocket - Real-time voice interaction"
        },
        "docs": {
            "swagger": "/docs",
            "redoc": "/redoc"
        }
    }


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.

    Returns:
        Health status of all services
    """
    services = {
        "api": "healthy",
        "session_manager": "healthy"
    }

    # Check LLM service
    try:
        llm_healthy = await llm_service.health_check()
        services["llm"] = "healthy" if llm_healthy else "degraded"
    except Exception as e:
        logger.error(f"LLM health check failed: {e}")
        services["llm"] = "unhealthy"

    # Check TTS service
    try:
        tts_healthy = await tts_service.health_check()
        services["tts"] = "healthy" if tts_healthy else "degraded"
    except Exception as e:
        logger.error(f"TTS health check failed: {e}")
        services["tts"] = "unhealthy"

    overall_status = "healthy" if all(s == "healthy" for s in services.values()) else "degraded"

    return HealthResponse(
        status=overall_status,
        version="2.1.0",
        timestamp=datetime.utcnow(),
        services=services
    )


@app.get("/metrics")
async def get_metrics():
    """
    Prometheus metrics endpoint.

    Returns:
        Prometheus metrics in text format
    """
    from prometheus_client import generate_latest, CONTENT_TYPE_LATEST

    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.get("/metrics/json")
async def get_metrics_json():
    """
    Get service metrics in JSON format.

    Returns:
        Metrics from all services
    """
    return {
        "session_manager": await session_manager.get_session_stats(),
        "llm_service": llm_service.get_metrics(),
        "tts_service": tts_service.get_metrics()
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Chat with the AI assistant.

    Args:
        request: Chat request containing user message and optional session ID

    Returns:
        AI assistant's response with session information
    """
    try:
        # Sanitize input
        message = InputSanitizer.sanitize_text(request.message)

        # Get or create session
        session = await session_manager.get_or_create_session(request.session_id)

        # Add user message to session
        await session_manager.add_message(session.session_id, MessageRole.USER, message)

        # Get conversation history
        conversation_history = await session_manager.get_conversation_history(session.session_id)

        # Get AI response
        ai_response = await llm_service.chat(conversation_history)

        # Add assistant response to session
        await session_manager.add_message(session.session_id, MessageRole.ASSISTANT, ai_response)

        return ChatResponse(
            response=ai_response,
            session_id=session.session_id,
            message_count=len(session.messages)
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error in chat endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """
    Stream chat responses from the AI assistant.

    Args:
        request: Chat request containing user message and optional session ID

    Returns:
        Server-sent events stream of AI responses
    """
    try:
        # Sanitize input
        message = InputSanitizer.sanitize_text(request.message)

        # Get or create session
        session = await session_manager.get_or_create_session(request.session_id)

        # Add user message to session
        await session_manager.add_message(session.session_id, MessageRole.USER, message)

        # Get conversation history
        conversation_history = await session_manager.get_conversation_history(session.session_id)

        async def event_stream() -> AsyncGenerator[str, None]:
            """Generate server-sent events."""
            full_response = ""

            try:
                # Send session info
                yield f"data: {json.dumps({'type': 'session', 'session_id': session.session_id})}\n\n"

                # Stream AI response
                async for chunk in llm_service.chat_stream(conversation_history):
                    full_response += chunk
                    yield f"data: {json.dumps({'type': 'chunk', 'content': chunk})}\n\n"

                # Add complete response to session
                await session_manager.add_message(session.session_id, MessageRole.ASSISTANT, full_response)

                # Send completion event
                yield f"data: {json.dumps({'type': 'done', 'message_count': len(session.messages)})}\n\n"

            except Exception as e:
                logger.error(f"Error in streaming response: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            }
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error in chat stream endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.post("/audio/upload", response_model=AudioUploadResponse)
async def upload_audio(
    file: UploadFile = File(...),
    session_id: str = None
):
    """
    Upload audio file for speech recognition.

    Args:
        file: Audio file upload
        session_id: Optional session ID

    Returns:
        Recognized text and AI response
    """
    temp_path = None

    try:
        # Validate file
        FileValidator.validate_audio_file(file)

        # Get safe temp path
        temp_path = FileValidator.get_safe_temp_path(file.filename)

        # Save uploaded file
        with open(temp_path, "wb") as f:
            content = await file.read()

            # Additional size check
            if len(content) > settings.max_upload_size_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File size exceeds maximum allowed size of {settings.max_upload_size_mb}MB"
                )

            f.write(content)

        # Recognize speech
        recognized_text = await speech_recognition_service.recognize_from_audio_file(temp_path)

        if not recognized_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Could not recognize speech from audio"
            )

        # Sanitize recognized text
        recognized_text = InputSanitizer.sanitize_text(recognized_text)

        # Get or create session
        session = await session_manager.get_or_create_session(session_id)

        # Add user message to session
        await session_manager.add_message(session.session_id, MessageRole.USER, recognized_text)

        # Get conversation history
        conversation_history = await session_manager.get_conversation_history(session.session_id)

        # Get AI response
        ai_response = await llm_service.chat(conversation_history)

        # Add assistant response to session
        await session_manager.add_message(session.session_id, MessageRole.ASSISTANT, ai_response)

        return AudioUploadResponse(
            recognized_text=recognized_text,
            ai_response=ai_response,
            session_id=session.session_id
        )

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error processing audio upload: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
    finally:
        # Always clean up temp file
        if temp_path:
            cleanup_temp_file(temp_path)


@app.post("/audio/synthesize")
async def synthesize_speech(request: TTSRequest):
    """
    Convert text to speech.

    Args:
        request: TTS request containing text and optional language

    Returns:
        Audio file as MP3
    """
    try:
        # Sanitize input
        text = InputSanitizer.sanitize_text(request.text, max_length=5000)

        # Generate speech
        audio_data = await tts_service.synthesize(text, request.language)

        return Response(
            content=audio_data,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": "attachment; filename=speech.mp3",
                "Cache-Control": f"public, max-age={settings.tts_cache_ttl}"
            }
        )

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error in synthesize endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.post("/session/reset")
async def reset_session(session_id: str = None):
    """
    Reset conversation history for a session.

    Args:
        session_id: Optional session ID (creates new if not provided)

    Returns:
        New or reset session information
    """
    try:
        if session_id:
            # Validate session ID
            session_id = InputSanitizer.sanitize_session_id(session_id)

            # Reset existing session
            success = await session_manager.reset_session(session_id)

            if not success:
                # Session doesn't exist, create new one
                session = await session_manager.create_session()
                return {
                    "message": "Session not found, created new session",
                    "session_id": session.session_id
                }

            return {
                "message": "Conversation history reset successfully",
                "session_id": session_id
            }
        else:
            # Create new session
            session = await session_manager.create_session()
            return {
                "message": "New session created",
                "session_id": session.session_id
            }

    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error resetting session: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.get("/session/stats")
async def get_session_stats():
    """Get statistics about active sessions."""
    try:
        stats = await session_manager.get_session_stats()
        return stats
    except Exception as e:
        logger.error(f"Error getting session stats: {e}", exc_info=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time voice interaction.

    Accepts JSON messages with:
    - type: "text", "reset", "ping"
    - data: message data
    - session_id: optional session ID
    """
    await websocket.accept()
    request_id = str(__import__('uuid').uuid4())
    logger.info(f"WebSocket connection established - id={request_id}")

    session_id = None

    try:
        while True:
            # Receive message
            data = await websocket.receive_text()

            try:
                message = json.loads(data)
            except json.JSONDecodeError:
                await websocket.send_json({
                    "type": "error",
                    "data": "Invalid JSON format"
                })
                continue

            message_type = message.get("type")
            message_data = message.get("data")
            session_id = message.get("session_id", session_id)

            if message_type == "text":
                # Sanitize input
                try:
                    message_data = InputSanitizer.sanitize_text(message_data)
                except ValueError as e:
                    await websocket.send_json({
                        "type": "error",
                        "data": str(e)
                    })
                    continue

                # Get or create session
                session = await session_manager.get_or_create_session(session_id)
                session_id = session.session_id

                # Add user message
                await session_manager.add_message(session_id, MessageRole.USER, message_data)

                # Get conversation history
                conversation_history = await session_manager.get_conversation_history(session_id)

                # Get AI response
                ai_response = await llm_service.chat(conversation_history)

                # Add assistant response
                await session_manager.add_message(session_id, MessageRole.ASSISTANT, ai_response)

                # Send response
                await websocket.send_json({
                    "type": "text",
                    "data": ai_response,
                    "session_id": session_id,
                    "message_count": len(session.messages)
                })

            elif message_type == "reset":
                if session_id:
                    await session_manager.reset_session(session_id)
                else:
                    session = await session_manager.create_session()
                    session_id = session.session_id

                await websocket.send_json({
                    "type": "info",
                    "data": "Conversation reset",
                    "session_id": session_id
                })

            elif message_type == "ping":
                await websocket.send_json({
                    "type": "pong",
                    "timestamp": datetime.utcnow().isoformat()
                })

            else:
                await websocket.send_json({
                    "type": "error",
                    "data": f"Unknown message type: {message_type}"
                })

    except WebSocketDisconnect:
        logger.info(f"WebSocket connection closed - id={request_id}")
    except Exception as e:
        logger.error(f"WebSocket error - id={request_id} error={e}", exc_info=True)
        try:
            await websocket.send_json({
                "type": "error",
                "data": str(e)
            })
        except:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    )
