import uuid
from typing import Dict, Optional
from datetime import datetime, timedelta
import asyncio
from backend.models import Session, Message, MessageRole
import logging

logger = logging.getLogger(__name__)


class SessionManager:
    """Manages user sessions with automatic cleanup."""

    def __init__(self, session_timeout_minutes: int = 30):
        self.sessions: Dict[str, Session] = {}
        self.session_timeout = timedelta(minutes=session_timeout_minutes)
        self._cleanup_task: Optional[asyncio.Task] = None
        self._lock = asyncio.Lock()

    async def start_cleanup_task(self):
        """Start the background cleanup task."""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            logger.info("Session cleanup task started")

    async def stop_cleanup_task(self):
        """Stop the background cleanup task."""
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            logger.info("Session cleanup task stopped")

    async def _cleanup_loop(self):
        """Background task to clean up expired sessions."""
        while True:
            try:
                await asyncio.sleep(300)  # Run every 5 minutes
                await self.cleanup_expired_sessions()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup loop: {e}")

    async def cleanup_expired_sessions(self):
        """Remove sessions that have been inactive for too long."""
        async with self._lock:
            now = datetime.utcnow()
            expired_sessions = [
                session_id
                for session_id, session in self.sessions.items()
                if now - session.last_activity > self.session_timeout
            ]

            for session_id in expired_sessions:
                del self.sessions[session_id]
                logger.info(f"Cleaned up expired session: {session_id}")

            if expired_sessions:
                logger.info(f"Cleaned up {len(expired_sessions)} expired sessions")

    async def create_session(self, metadata: Optional[Dict[str, str]] = None) -> Session:
        """Create a new session."""
        async with self._lock:
            session_id = str(uuid.uuid4())
            session = Session(
                session_id=session_id,
                metadata=metadata or {}
            )
            self.sessions[session_id] = session
            logger.info(f"Created new session: {session_id}")
            return session

    async def get_session(self, session_id: str) -> Optional[Session]:
        """Get a session by ID."""
        async with self._lock:
            session = self.sessions.get(session_id)
            if session:
                session.last_activity = datetime.utcnow()
            return session

    async def get_or_create_session(self, session_id: Optional[str] = None) -> Session:
        """Get existing session or create a new one."""
        if session_id:
            session = await self.get_session(session_id)
            if session:
                return session
            logger.warning(f"Session {session_id} not found, creating new session")

        return await self.create_session()

    async def add_message(self, session_id: str, role: MessageRole, content: str) -> bool:
        """Add a message to a session."""
        async with self._lock:
            session = self.sessions.get(session_id)
            if not session:
                logger.warning(f"Attempted to add message to non-existent session: {session_id}")
                return False

            message = Message(role=role, content=content)
            session.messages.append(message)
            session.last_activity = datetime.utcnow()
            return True

    async def get_conversation_history(self, session_id: str) -> list:
        """Get conversation history for a session in LLM format."""
        async with self._lock:
            session = self.sessions.get(session_id)
            if not session:
                return []

            return [
                {"role": msg.role.value, "content": msg.content}
                for msg in session.messages
            ]

    async def reset_session(self, session_id: str) -> bool:
        """Reset a session's conversation history."""
        async with self._lock:
            session = self.sessions.get(session_id)
            if not session:
                return False

            session.messages = []
            session.last_activity = datetime.utcnow()
            logger.info(f"Reset session: {session_id}")
            return True

    async def delete_session(self, session_id: str) -> bool:
        """Delete a session."""
        async with self._lock:
            if session_id in self.sessions:
                del self.sessions[session_id]
                logger.info(f"Deleted session: {session_id}")
                return True
            return False

    async def get_session_count(self) -> int:
        """Get the total number of active sessions."""
        async with self._lock:
            return len(self.sessions)

    async def get_session_stats(self) -> Dict:
        """Get statistics about active sessions."""
        async with self._lock:
            total_sessions = len(self.sessions)
            total_messages = sum(len(s.messages) for s in self.sessions.values())
            avg_messages = total_messages / total_sessions if total_sessions > 0 else 0

            return {
                "total_sessions": total_sessions,
                "total_messages": total_messages,
                "avg_messages_per_session": round(avg_messages, 2)
            }


# Global session manager instance
session_manager = SessionManager()
