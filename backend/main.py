from fastapi import FastAPI, WebSocket, WebSocketDisconnect, UploadFile, File, HTTPException
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import logging
import json
import os
import sys
from pathlib import Path

# Add backend directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.config import settings
from backend.services.speech_recognition import speech_recognition_service
from backend.services.llm_service import llm_service
from backend.services.tts_service import tts_service

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Create FastAPI app
app = FastAPI(
    title="Voice Agent API",
    description="AI-powered voice agent with speech recognition and synthesis",
    version="1.0.0"
)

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


class ChatRequest(BaseModel):
    """Request model for chat endpoint."""
    message: str


class ChatResponse(BaseModel):
    """Response model for chat endpoint."""
    response: str


class TTSRequest(BaseModel):
    """Request model for text-to-speech."""
    text: str


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Voice Agent API",
        "version": "1.0.0",
        "endpoints": {
            "/chat": "POST - Send text message to AI",
            "/audio/upload": "POST - Upload audio for speech recognition",
            "/audio/synthesize": "POST - Convert text to speech",
            "/ws": "WebSocket - Real-time voice interaction",
            "/reset": "POST - Reset conversation history"
        }
    }


@app.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Chat with the AI assistant.

    Args:
        request: Chat request containing user message

    Returns:
        AI assistant's response
    """
    try:
        response = await llm_service.chat(request.message)
        return ChatResponse(response=response)
    except Exception as e:
        logger.error(f"Error in chat endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/audio/upload")
async def upload_audio(file: UploadFile = File(...)):
    """
    Upload audio file for speech recognition.

    Args:
        file: Audio file upload

    Returns:
        Recognized text and AI response
    """
    try:
        # Save uploaded file temporarily
        temp_path = f"/tmp/{file.filename}"
        with open(temp_path, "wb") as f:
            content = await file.read()
            f.write(content)

        # Recognize speech
        recognized_text = await speech_recognition_service.recognize_from_audio_file(temp_path)

        # Clean up temp file
        os.remove(temp_path)

        if not recognized_text:
            raise HTTPException(status_code=400, detail="Could not recognize speech")

        # Get AI response
        ai_response = await llm_service.chat(recognized_text)

        return {
            "recognized_text": recognized_text,
            "ai_response": ai_response
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error processing audio upload: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/audio/synthesize")
async def synthesize_speech(request: TTSRequest):
    """
    Convert text to speech.

    Args:
        request: TTS request containing text

    Returns:
        Audio file as MP3
    """
    try:
        audio_data = await tts_service.synthesize(request.text)
        return Response(
            content=audio_data,
            media_type="audio/mpeg",
            headers={"Content-Disposition": "attachment; filename=speech.mp3"}
        )
    except Exception as e:
        logger.error(f"Error in synthesize endpoint: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/reset")
async def reset_conversation():
    """Reset the conversation history."""
    try:
        llm_service.reset_conversation()
        return {"message": "Conversation history reset successfully"}
    except Exception as e:
        logger.error(f"Error resetting conversation: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time voice interaction.

    Accepts JSON messages with:
    - type: "text" or "audio"
    - data: text string or base64 encoded audio
    """
    await websocket.accept()
    logger.info("WebSocket connection established")

    try:
        while True:
            # Receive message
            data = await websocket.receive_text()
            message = json.loads(data)

            message_type = message.get("type")
            message_data = message.get("data")

            if message_type == "text":
                # Process text message
                response = await llm_service.chat(message_data)
                await websocket.send_json({
                    "type": "text",
                    "data": response
                })

            elif message_type == "reset":
                # Reset conversation
                llm_service.reset_conversation()
                await websocket.send_json({
                    "type": "info",
                    "data": "Conversation reset"
                })

            else:
                await websocket.send_json({
                    "type": "error",
                    "data": f"Unknown message type: {message_type}"
                })

    except WebSocketDisconnect:
        logger.info("WebSocket connection closed")
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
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
        reload=True
    )
