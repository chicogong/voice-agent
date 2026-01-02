// DOM Elements
const chatMessages = document.getElementById('chatMessages');
const textInput = document.getElementById('textInput');
const sendBtn = document.getElementById('sendBtn');
const recordBtn = document.getElementById('recordBtn');
const resetBtn = document.getElementById('resetBtn');
const recordIcon = document.getElementById('recordIcon');
const recordText = document.getElementById('recordText');
const statusDiv = document.getElementById('status');

// State
let ws = null;
let isRecording = false;
let mediaRecorder = null;
let audioChunks = [];
let sessionId = localStorage.getItem('voice_agent_session_id') || null;
let isConnected = false;

// API Base URL
const API_BASE = window.location.origin;

// Initialize
function init() {
    // Event Listeners
    sendBtn.addEventListener('click', sendTextMessage);
    textInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault();
            sendTextMessage();
        }
    });
    recordBtn.addEventListener('click', toggleRecording);
    resetBtn.addEventListener('click', resetConversation);

    // Connect WebSocket
    connectWebSocket();

    // Load session if exists
    if (sessionId) {
        showStatus(`Session restored: ${sessionId.substring(0, 8)}...`, 'info');
    }
}

// WebSocket Connection
function connectWebSocket() {
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${wsProtocol}//${window.location.host}/ws`;

    try {
        ws = new WebSocket(wsUrl);

        ws.onopen = () => {
            isConnected = true;
            showStatus('Connected to server', 'success');

            // Send ping to keep connection alive
            setInterval(() => {
                if (ws && ws.readyState === WebSocket.OPEN) {
                    ws.send(JSON.stringify({ type: 'ping' }));
                }
            }, 30000);
        };

        ws.onmessage = (event) => {
            try {
                const message = JSON.parse(event.data);
                handleWebSocketMessage(message);
            } catch (e) {
                console.error('Failed to parse WebSocket message:', e);
            }
        };

        ws.onerror = (error) => {
            showStatus('Connection error occurred', 'error');
            console.error('WebSocket error:', error);
            isConnected = false;
        };

        ws.onclose = () => {
            isConnected = false;
            showStatus('Disconnected. Reconnecting...', 'info');
            setTimeout(connectWebSocket, 3000);
        };
    } catch (error) {
        console.error('Failed to create WebSocket:', error);
        showStatus('Failed to connect to server', 'error');
    }
}

// Handle WebSocket Messages
function handleWebSocketMessage(message) {
    switch (message.type) {
        case 'text':
            addMessage(message.data, 'assistant');
            if (message.session_id) {
                sessionId = message.session_id;
                localStorage.setItem('voice_agent_session_id', sessionId);
            }
            speakText(message.data);
            break;

        case 'info':
            showStatus(message.data, 'info');
            if (message.session_id) {
                sessionId = message.session_id;
                localStorage.setItem('voice_agent_session_id', sessionId);
            }
            break;

        case 'error':
            showStatus(message.data, 'error');
            break;

        case 'pong':
            // Connection is alive
            break;

        default:
            console.warn('Unknown message type:', message.type);
    }
}

// Send Text Message
async function sendTextMessage() {
    const text = textInput.value.trim();
    if (!text) return;

    // Disable input while processing
    textInput.disabled = true;
    sendBtn.disabled = true;

    try {
        // Add user message to chat
        addMessage(text, 'user');
        textInput.value = '';

        if (isConnected && ws && ws.readyState === WebSocket.OPEN) {
            // Send via WebSocket
            ws.send(JSON.stringify({
                type: 'text',
                data: text,
                session_id: sessionId
            }));
        } else {
            // Fallback to HTTP API
            showStatus('Sending via HTTP...', 'info');

            const response = await fetch(`${API_BASE}/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({
                    message: text,
                    session_id: sessionId
                })
            });

            if (!response.ok) {
                const error = await response.json();
                throw new Error(error.detail || 'Request failed');
            }

            const data = await response.json();
            sessionId = data.session_id;
            localStorage.setItem('voice_agent_session_id', sessionId);

            addMessage(data.response, 'assistant');
            speakText(data.response);
            showStatus('Message sent successfully', 'success');
        }
    } catch (error) {
        showStatus(`Error: ${error.message}`, 'error');
        console.error('Send message error:', error);
    } finally {
        // Re-enable input
        textInput.disabled = false;
        sendBtn.disabled = false;
        textInput.focus();
    }
}

// Toggle Recording
async function toggleRecording() {
    if (!isRecording) {
        await startRecording();
    } else {
        await stopRecording();
    }
}

// Start Recording
async function startRecording() {
    try {
        const stream = await navigator.mediaDevices.getUserMedia({
            audio: {
                echoCancellation: true,
                noiseSuppression: true,
                sampleRate: 16000
            }
        });

        mediaRecorder = new MediaRecorder(stream, {
            mimeType: 'audio/webm'
        });
        audioChunks = [];

        mediaRecorder.ondataavailable = (event) => {
            if (event.data.size > 0) {
                audioChunks.push(event.data);
            }
        };

        mediaRecorder.onstop = async () => {
            const audioBlob = new Blob(audioChunks, { type: 'audio/webm' });
            await processAudio(audioBlob);
            stream.getTracks().forEach(track => track.stop());
        };

        mediaRecorder.start();
        isRecording = true;
        recordBtn.classList.add('recording');
        recordIcon.textContent = '⏹️';
        recordText.textContent = 'Stop Recording';
        showStatus('Recording... Speak now', 'info');
    } catch (error) {
        showStatus(`Microphone error: ${error.message}`, 'error');
        console.error('Recording error:', error);
    }
}

// Stop Recording
async function stopRecording() {
    if (mediaRecorder && isRecording) {
        mediaRecorder.stop();
        isRecording = false;
        recordBtn.classList.remove('recording');
        recordIcon.textContent = '🎤';
        recordText.textContent = 'Start Recording';
        showStatus('Processing audio...', 'info');
    }
}

// Process Audio
async function processAudio(audioBlob) {
    try {
        const formData = new FormData();
        formData.append('file', audioBlob, 'recording.webm');

        if (sessionId) {
            formData.append('session_id', sessionId);
        }

        const response = await fetch(`${API_BASE}/audio/upload`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Audio processing failed');
        }

        const data = await response.json();

        sessionId = data.session_id;
        localStorage.setItem('voice_agent_session_id', sessionId);

        addMessage(data.recognized_text, 'user');
        addMessage(data.ai_response, 'assistant');
        speakText(data.ai_response);
        showStatus('Audio processed successfully', 'success');
    } catch (error) {
        showStatus(`Error: ${error.message}`, 'error');
        console.error('Audio processing error:', error);
    }
}

// Speak Text (TTS)
async function speakText(text) {
    try {
        // Use Web Speech API if available
        if ('speechSynthesis' in window) {
            // Cancel any ongoing speech
            speechSynthesis.cancel();

            const utterance = new SpeechSynthesisUtterance(text);
            utterance.rate = 1.0;
            utterance.pitch = 1.0;
            utterance.volume = 1.0;
            utterance.lang = 'en-US';

            utterance.onerror = (event) => {
                console.error('Speech synthesis error:', event);
                // Fallback to server TTS on error
                serverTTS(text);
            };

            speechSynthesis.speak(utterance);
        } else {
            // Fallback to server TTS
            await serverTTS(text);
        }
    } catch (error) {
        console.error('TTS error:', error);
    }
}

// Server-side TTS
async function serverTTS(text) {
    try {
        const response = await fetch(`${API_BASE}/audio/synthesize`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ text: text })
        });

        if (!response.ok) throw new Error('TTS request failed');

        const audioBlob = await response.blob();
        const audioUrl = URL.createObjectURL(audioBlob);
        const audio = new Audio(audioUrl);

        audio.onended = () => URL.revokeObjectURL(audioUrl);
        await audio.play();
    } catch (error) {
        console.error('Server TTS error:', error);
    }
}

// Reset Conversation
async function resetConversation() {
    if (!confirm('Are you sure you want to reset the conversation?')) {
        return;
    }

    try {
        if (isConnected && ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
                type: 'reset',
                session_id: sessionId
            }));
        } else {
            const response = await fetch(`${API_BASE}/session/reset`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ session_id: sessionId })
            });

            if (!response.ok) throw new Error('Reset failed');

            const data = await response.json();
            sessionId = data.session_id;
            localStorage.setItem('voice_agent_session_id', sessionId);
        }

        // Clear chat UI
        chatMessages.innerHTML = `
            <div class="message system-message">
                <p>Conversation reset. How can I help you?</p>
            </div>
        `;

        showStatus('Conversation reset successfully', 'success');
    } catch (error) {
        showStatus(`Error: ${error.message}`, 'error');
        console.error('Reset error:', error);
    }
}

// Add Message to Chat
function addMessage(text, sender) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}-message`;

    const p = document.createElement('p');
    p.textContent = text;
    messageDiv.appendChild(p);

    // Add timestamp
    const time = document.createElement('span');
    time.className = 'timestamp';
    time.textContent = new Date().toLocaleTimeString();
    messageDiv.appendChild(time);

    chatMessages.appendChild(messageDiv);

    // Smooth scroll to bottom
    chatMessages.scrollTo({
        top: chatMessages.scrollHeight,
        behavior: 'smooth'
    });
}

// Show Status
let statusTimeout = null;
function showStatus(message, type) {
    statusDiv.textContent = message;
    statusDiv.className = `status ${type}`;

    // Clear previous timeout
    if (statusTimeout) {
        clearTimeout(statusTimeout);
    }

    // Auto-hide after 5 seconds
    statusTimeout = setTimeout(() => {
        statusDiv.textContent = '';
        statusDiv.className = 'status';
    }, 5000);
}

// Initialize app when DOM is ready
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}

// Handle page unload
window.addEventListener('beforeunload', () => {
    if (ws) {
        ws.close();
    }
    if (mediaRecorder && isRecording) {
        mediaRecorder.stop();
    }
});
