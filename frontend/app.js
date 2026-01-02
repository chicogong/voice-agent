// DOM Elements
const chatMessages = document.getElementById('chatMessages');
const textInput = document.getElementById('textInput');
const sendBtn = document.getElementById('sendBtn');
const recordBtn = document.getElementById('recordBtn');
const resetBtn = document.getElementById('resetBtn');
const recordIcon = document.getElementById('recordIcon');
const recordText = document.getElementById('recordText');
const statusDiv = document.getElementById('status');

// WebSocket connection
let ws = null;
let isRecording = false;
let mediaRecorder = null;
let audioChunks = [];

// API Base URL
const API_BASE = window.location.origin;

// Initialize
function init() {
    // Event Listeners
    sendBtn.addEventListener('click', sendTextMessage);
    textInput.addEventListener('keypress', (e) => {
        if (e.key === 'Enter') sendTextMessage();
    });
    recordBtn.addEventListener('click', toggleRecording);
    resetBtn.addEventListener('click', resetConversation);

    // Connect WebSocket
    connectWebSocket();
}

// WebSocket Connection
function connectWebSocket() {
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${wsProtocol}//${window.location.host}/ws`;

    ws = new WebSocket(wsUrl);

    ws.onopen = () => {
        showStatus('Connected to server', 'success');
    };

    ws.onmessage = (event) => {
        const message = JSON.parse(event.data);
        handleWebSocketMessage(message);
    };

    ws.onerror = (error) => {
        showStatus('WebSocket error occurred', 'error');
        console.error('WebSocket error:', error);
    };

    ws.onclose = () => {
        showStatus('Disconnected from server. Reconnecting...', 'info');
        setTimeout(connectWebSocket, 3000);
    };
}

// Handle WebSocket Messages
function handleWebSocketMessage(message) {
    if (message.type === 'text') {
        addMessage(message.data, 'assistant');
        speakText(message.data);
    } else if (message.type === 'info') {
        showStatus(message.data, 'info');
    } else if (message.type === 'error') {
        showStatus(message.data, 'error');
    }
}

// Send Text Message
async function sendTextMessage() {
    const text = textInput.value.trim();
    if (!text) return;

    // Add user message to chat
    addMessage(text, 'user');
    textInput.value = '';

    try {
        if (ws && ws.readyState === WebSocket.OPEN) {
            // Send via WebSocket
            ws.send(JSON.stringify({
                type: 'text',
                data: text
            }));
        } else {
            // Fallback to HTTP API
            const response = await fetch(`${API_BASE}/chat`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ message: text })
            });

            const data = await response.json();
            addMessage(data.response, 'assistant');
            speakText(data.response);
        }
    } catch (error) {
        showStatus('Error sending message: ' + error.message, 'error');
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
        const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
        mediaRecorder = new MediaRecorder(stream);
        audioChunks = [];

        mediaRecorder.ondataavailable = (event) => {
            audioChunks.push(event.data);
        };

        mediaRecorder.onstop = async () => {
            const audioBlob = new Blob(audioChunks, { type: 'audio/wav' });
            await processAudio(audioBlob);
            stream.getTracks().forEach(track => track.stop());
        };

        mediaRecorder.start();
        isRecording = true;
        recordBtn.classList.add('recording');
        recordIcon.textContent = '⏹️';
        recordText.textContent = 'Stop Recording';
        showStatus('Recording...', 'info');
    } catch (error) {
        showStatus('Error accessing microphone: ' + error.message, 'error');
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
        formData.append('file', audioBlob, 'recording.wav');

        const response = await fetch(`${API_BASE}/audio/upload`, {
            method: 'POST',
            body: formData
        });

        if (!response.ok) {
            throw new Error('Failed to process audio');
        }

        const data = await response.json();
        addMessage(data.recognized_text, 'user');
        addMessage(data.ai_response, 'assistant');
        speakText(data.ai_response);
        showStatus('Audio processed successfully', 'success');
    } catch (error) {
        showStatus('Error processing audio: ' + error.message, 'error');
    }
}

// Speak Text (TTS)
async function speakText(text) {
    try {
        // Use Web Speech API if available
        if ('speechSynthesis' in window) {
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.rate = 1.0;
            utterance.pitch = 1.0;
            utterance.volume = 1.0;
            speechSynthesis.speak(utterance);
        } else {
            // Fallback to server TTS
            const response = await fetch(`${API_BASE}/audio/synthesize`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify({ text: text })
            });

            const audioBlob = await response.blob();
            const audioUrl = URL.createObjectURL(audioBlob);
            const audio = new Audio(audioUrl);
            audio.play();
        }
    } catch (error) {
        console.error('Error speaking text:', error);
    }
}

// Reset Conversation
async function resetConversation() {
    try {
        if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({
                type: 'reset'
            }));
        } else {
            await fetch(`${API_BASE}/reset`, { method: 'POST' });
        }

        // Clear chat messages except welcome message
        chatMessages.innerHTML = `
            <div class="message system-message">
                <p>Conversation reset. How can I help you?</p>
            </div>
        `;
        showStatus('Conversation reset successfully', 'success');
    } catch (error) {
        showStatus('Error resetting conversation: ' + error.message, 'error');
    }
}

// Add Message to Chat
function addMessage(text, sender) {
    const messageDiv = document.createElement('div');
    messageDiv.className = `message ${sender}-message`;

    const p = document.createElement('p');
    p.textContent = text;
    messageDiv.appendChild(p);

    chatMessages.appendChild(messageDiv);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

// Show Status
function showStatus(message, type) {
    statusDiv.textContent = message;
    statusDiv.className = `status ${type}`;

    setTimeout(() => {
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
