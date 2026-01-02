# Voice Agent

An AI-powered voice assistant with speech recognition, natural language processing, and text-to-speech capabilities. Built with FastAPI, Claude AI, and modern web technologies.

## Features

- **Speech Recognition**: Convert voice input to text using Google Speech Recognition
- **AI Conversation**: Intelligent responses powered by Claude AI (Anthropic)
- **Text-to-Speech**: Convert AI responses back to voice
- **Real-time Communication**: WebSocket support for low-latency interactions
- **Web Interface**: Modern, responsive UI for easy interaction
- **REST API**: Full-featured API for integration with other applications

## Architecture

```
voice-agent/
├── backend/
│   ├── main.py                    # FastAPI application
│   ├── config.py                  # Configuration management
│   ├── requirements.txt           # Python dependencies
│   └── services/
│       ├── speech_recognition.py  # Speech-to-text service
│       ├── llm_service.py        # Claude AI integration
│       └── tts_service.py        # Text-to-speech service
├── frontend/
│   ├── index.html                # Web interface
│   ├── app.js                    # Frontend logic
│   └── styles.css                # Styling
└── .env.example                  # Environment variables template
```

## Technology Stack

### Backend
- **FastAPI**: Modern, fast web framework for building APIs
- **Anthropic Claude**: Advanced AI language model
- **SpeechRecognition**: Python library for speech-to-text
- **gTTS**: Google Text-to-Speech
- **WebSockets**: Real-time bidirectional communication

### Frontend
- **HTML5/CSS3**: Modern web standards
- **Vanilla JavaScript**: No framework dependencies
- **Web Speech API**: Browser-native speech synthesis
- **WebSocket Client**: Real-time server communication

## Installation

### Prerequisites
- Python 3.8 or higher
- pip (Python package manager)
- Anthropic API key

### Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/chicogong/voice-agent.git
   cd voice-agent
   ```

2. **Create and activate virtual environment**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r backend/requirements.txt
   ```

4. **Configure environment variables**
   ```bash
   cp .env.example .env
   ```

   Edit `.env` and add your API keys:
   ```
   ANTHROPIC_API_KEY=your_anthropic_api_key_here
   ```

5. **Run the application**
   ```bash
   cd backend
   python main.py
   ```

   The server will start at `http://localhost:8000`

## Usage

### Web Interface

1. Open your browser and navigate to `http://localhost:8000/static/index.html`
2. Use one of the following interaction methods:
   - **Text Input**: Type your message and click "Send"
   - **Voice Input**: Click "Start Recording", speak your message, then click "Stop Recording"
3. The AI will respond with both text and voice
4. Click "Reset Conversation" to start a new conversation

### API Endpoints

#### Chat with AI
```bash
POST /chat
Content-Type: application/json

{
  "message": "Hello, how are you?"
}
```

#### Upload Audio
```bash
POST /audio/upload
Content-Type: multipart/form-data

file: <audio_file>
```

#### Text-to-Speech
```bash
POST /audio/synthesize
Content-Type: application/json

{
  "text": "Hello, this is a test"
}
```

#### Reset Conversation
```bash
POST /reset
```

#### WebSocket Connection
```javascript
const ws = new WebSocket('ws://localhost:8000/ws');

// Send message
ws.send(JSON.stringify({
  type: 'text',
  data: 'Hello!'
}));

// Reset conversation
ws.send(JSON.stringify({
  type: 'reset'
}));
```

## Configuration

All configuration is managed through environment variables in the `.env` file:

| Variable | Description | Default |
|----------|-------------|---------|
| `ANTHROPIC_API_KEY` | Your Anthropic API key | Required |
| `HOST` | Server host | 0.0.0.0 |
| `PORT` | Server port | 8000 |
| `LLM_MODEL` | Claude model to use | claude-3-5-sonnet-20241022 |
| `MAX_TOKENS` | Max tokens in response | 1024 |
| `TTS_LANGUAGE` | Text-to-speech language | en |

## Development

### Project Structure

- **backend/main.py**: FastAPI application with all endpoints
- **backend/config.py**: Configuration using Pydantic Settings
- **backend/services/**: Modular services for different functionalities
- **frontend/**: Static web interface files

### Adding New Features

1. **New API Endpoint**: Add to `backend/main.py`
2. **New Service**: Create in `backend/services/`
3. **UI Updates**: Modify files in `frontend/`

### Running in Development Mode

```bash
cd backend
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

## API Documentation

Once the server is running, visit:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Troubleshooting

### Speech Recognition Issues
- Ensure your audio file is in a supported format (WAV, FLAC, etc.)
- Check your internet connection (Google Speech Recognition requires internet)

### API Key Errors
- Verify your `ANTHROPIC_API_KEY` is correctly set in `.env`
- Ensure the API key is valid and has sufficient credits

### WebSocket Connection Failed
- Check if the server is running
- Verify firewall settings allow WebSocket connections
- Try using the HTTP API endpoints as a fallback

## Future Enhancements

- [ ] Support for multiple languages
- [ ] Voice activity detection
- [ ] Conversation history persistence
- [ ] User authentication
- [ ] Multiple AI model support
- [ ] Custom wake word detection
- [ ] Mobile app integration

## License

MIT License - feel free to use this project for your own purposes.

## Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## Acknowledgments

- Anthropic for Claude AI
- FastAPI for the excellent web framework
- Google for Speech Recognition services
