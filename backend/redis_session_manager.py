import uuid
import json
from typing import Dict, Optional
from datetime import datetime, timedelta
import asyncio
import logging
from backend.models import Session, Message, MessageRole
from backend.config import settings

try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False

logger = logging.getLogger(__name__)


class RedisSessionManager:
    """Session manager with Redis persistence and in-memory fallback."""

    def __init__(self):
        self.redis_enabled = settings.redis_enabled and REDIS_AVAILABLE
        self.session_timeout = timedelta(minutes=settings.session_timeout_minutes)
        self._lock = asyncio.Lock()

        # In-memory fallback
        self.memory_sessions: Dict[str, Session] = {}

        # Redis client (initialized in start)
        self.redis: Optional[aioredis.Redis] = None
        self._cleanup_task: Optional[asyncio.Task] = None

    async def start(self):
        """Initialize Redis connection."""
        if self.redis_enabled:
            try:
                self.redis = await aioredis.from_url(
                    settings.redis_url,
                    encoding="utf-8",
                    decode_responses=True,
                    max_connections=settings.redis_max_connections,
                    socket_keepalive=settings.redis_socket_keepalive,
                    socket_timeout=settings.redis_socket_timeout
                )
                # Test connection
                await self.redis.ping()
                logger.info(f"Redis session manager connected to {settings.redis_url}")
            except Exception as e:
                logger.error(f"Failed to connect to Redis: {e}. Using in-memory fallback.")
                self.redis_enabled = False
                self.redis = None
        else:
            logger.info("Redis disabled. Using in-memory session storage.")

        # Start cleanup task for in-memory sessions
        if not self.redis_enabled:
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def stop(self):
        """Cleanup Redis connection."""
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass

        if self.redis:
            await self.redis.close()
            logger.info("Redis session manager disconnected")

    async def _cleanup_loop(self):
        """Background task to clean up expired in-memory sessions."""
        while True:
            try:
                await asyncio.sleep(300)  # Every 5 minutes
                await self._cleanup_expired_memory_sessions()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in cleanup loop: {e}")

    async def _cleanup_expired_memory_sessions(self):
        """Remove expired in-memory sessions."""
        async with self._lock:
            now = datetime.utcnow()
            expired = [
                sid for sid, session in self.memory_sessions.items()
                if now - session.last_activity > self.session_timeout
            ]
            for sid in expired:
                del self.memory_sessions[sid]
            if expired:
                logger.info(f"Cleaned up {len(expired)} expired in-memory sessions")

    def _session_key(self, session_id: str) -> str:
        """Generate Redis key for session."""
        return f"session:{session_id}"

    def _serialize_session(self, session: Session) -> str:
        """Serialize session to JSON."""
        return json.dumps({
            "session_id": session.session_id,
            "created_at": session.created_at.isoformat(),
            "last_activity": session.last_activity.isoformat(),
            "messages": [
                {
                    "role": msg.role.value,
                    "content": msg.content,
                    "timestamp": msg.timestamp.isoformat()
                }
                for msg in session.messages
            ],
            "metadata": session.metadata
        })

    def _deserialize_session(self, data: str) -> Session:
        """Deserialize session from JSON."""
        obj = json.loads(data)
        return Session(
            session_id=obj["session_id"],
            created_at=datetime.fromisoformat(obj["created_at"]),
            last_activity=datetime.fromisoformat(obj["last_activity"]),
            messages=[
                Message(
                    role=MessageRole(msg["role"]),
                    content=msg["content"],
                    timestamp=datetime.fromisoformat(msg["timestamp"])
                )
                for msg in obj["messages"]
            ],
            metadata=obj.get("metadata", {})
        )

    async def create_session(self, metadata: Optional[Dict[str, str]] = None) -> Session:
        """Create a new session."""
        session_id = str(uuid.uuid4())
        session = Session(
            session_id=session_id,
            metadata=metadata or {}
        )

        if self.redis_enabled and self.redis:
            try:
                key = self._session_key(session_id)
                await self.redis.setex(
                    key,
                    int(self.session_timeout.total_seconds()),
                    self._serialize_session(session)
                )
                logger.info(f"Created session in Redis: {session_id}")
            except Exception as e:
                logger.error(f"Redis create session failed: {e}. Using memory fallback.")
                async with self._lock:
                    self.memory_sessions[session_id] = session
        else:
            async with self._lock:
                self.memory_sessions[session_id] = session

        logger.info(f"Created new session: {session_id}")
        return session

    async def get_session(self, session_id: str) -> Optional[Session]:
        """Get a session by ID."""
        if self.redis_enabled and self.redis:
            try:
                key = self._session_key(session_id)
                data = await self.redis.get(key)

                if data:
                    session = self._deserialize_session(data)
                    # Update last activity and extend TTL
                    session.last_activity = datetime.utcnow()
                    await self.redis.setex(
                        key,
                        int(self.session_timeout.total_seconds()),
                        self._serialize_session(session)
                    )
                    return session
                return None
            except Exception as e:
                logger.error(f"Redis get session failed: {e}. Checking memory fallback.")
                async with self._lock:
                    session = self.memory_sessions.get(session_id)
                    if session:
                        session.last_activity = datetime.utcnow()
                    return session
        else:
            async with self._lock:
                session = self.memory_sessions.get(session_id)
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
        session = await self.get_session(session_id)
        if not session:
            logger.warning(f"Attempted to add message to non-existent session: {session_id}")
            return False

        message = Message(role=role, content=content)
        session.messages.append(message)
        session.last_activity = datetime.utcnow()

        # Enforce max messages limit
        if len(session.messages) > settings.max_messages_per_session:
            # Keep last N messages
            session.messages = session.messages[-settings.max_messages_per_session:]
            logger.info(f"Trimmed session {session_id} to {settings.max_messages_per_session} messages")

        # Save updated session
        if self.redis_enabled and self.redis:
            try:
                key = self._session_key(session_id)
                await self.redis.setex(
                    key,
                    int(self.session_timeout.total_seconds()),
                    self._serialize_session(session)
                )
                return True
            except Exception as e:
                logger.error(f"Redis add message failed: {e}")
                async with self._lock:
                    self.memory_sessions[session_id] = session
                return True
        else:
            async with self._lock:
                self.memory_sessions[session_id] = session
            return True

    async def get_conversation_history(self, session_id: str) -> list:
        """Get conversation history for a session in LLM format."""
        session = await self.get_session(session_id)
        if not session:
            return []

        return [
            {"role": msg.role.value, "content": msg.content}
            for msg in session.messages
        ]

    async def reset_session(self, session_id: str) -> bool:
        """Reset a session's conversation history."""
        session = await self.get_session(session_id)
        if not session:
            return False

        session.messages = []
        session.last_activity = datetime.utcnow()

        if self.redis_enabled and self.redis:
            try:
                key = self._session_key(session_id)
                await self.redis.setex(
                    key,
                    int(self.session_timeout.total_seconds()),
                    self._serialize_session(session)
                )
            except Exception as e:
                logger.error(f"Redis reset session failed: {e}")
                async with self._lock:
                    self.memory_sessions[session_id] = session
        else:
            async with self._lock:
                self.memory_sessions[session_id] = session

        logger.info(f"Reset session: {session_id}")
        return True

    async def delete_session(self, session_id: str) -> bool:
        """Delete a session."""
        if self.redis_enabled and self.redis:
            try:
                key = self._session_key(session_id)
                deleted = await self.redis.delete(key)
                logger.info(f"Deleted session from Redis: {session_id}")
                return bool(deleted)
            except Exception as e:
                logger.error(f"Redis delete session failed: {e}")
                async with self._lock:
                    if session_id in self.memory_sessions:
                        del self.memory_sessions[session_id]
                        return True
                return False
        else:
            async with self._lock:
                if session_id in self.memory_sessions:
                    del self.memory_sessions[session_id]
                    logger.info(f"Deleted session: {session_id}")
                    return True
            return False

    async def get_session_count(self) -> int:
        """Get the total number of active sessions."""
        if self.redis_enabled and self.redis:
            try:
                keys = await self.redis.keys("session:*")
                return len(keys)
            except Exception as e:
                logger.error(f"Redis get session count failed: {e}")
                async with self._lock:
                    return len(self.memory_sessions)
        else:
            async with self._lock:
                return len(self.memory_sessions)

    async def get_session_stats(self) -> Dict:
        """Get statistics about active sessions."""
        total_sessions = await self.get_session_count()

        if self.redis_enabled and self.redis:
            # For Redis, we'd need to scan all sessions (expensive)
            # Return basic stats for now
            return {
                "total_sessions": total_sessions,
                "storage": "redis",
                "redis_url": settings.redis_url.split('@')[-1] if '@' in settings.redis_url else settings.redis_url
            }
        else:
            async with self._lock:
                total_messages = sum(len(s.messages) for s in self.memory_sessions.values())
                avg_messages = total_messages / total_sessions if total_sessions > 0 else 0

                return {
                    "total_sessions": total_sessions,
                    "total_messages": total_messages,
                    "avg_messages_per_session": round(avg_messages, 2),
                    "storage": "memory"
                }

    async def health_check(self) -> bool:
        """Check if session manager is healthy."""
        if self.redis_enabled and self.redis:
            try:
                await self.redis.ping()
                return True
            except Exception as e:
                logger.error(f"Redis health check failed: {e}")
                return False
        return True  # Memory storage always healthy


# Global instance
redis_session_manager = RedisSessionManager()
