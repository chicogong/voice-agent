from pydantic_settings import BaseSettings
from typing import List
import os


class Settings(BaseSettings):
    """Application settings."""

    # API Keys
    anthropic_api_key: str = ""
    openai_api_key: str = ""

    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = False
    workers: int = 1

    # CORS Settings
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # LLM Configuration
    llm_provider: str = "anthropic"
    llm_model: str = "claude-3-5-sonnet-20241022"
    max_tokens: int = 1024
    temperature: float = 0.7
    streaming_enabled: bool = True

    # TTS Configuration
    tts_provider: str = "gtts"
    tts_language: str = "en"
    tts_cache_enabled: bool = True
    tts_cache_ttl: int = 3600  # seconds

    # Session Management
    session_timeout_minutes: int = 30
    max_sessions: int = 1000
    max_messages_per_session: int = 100

    # File Upload Configuration
    max_upload_size_mb: int = 10
    allowed_audio_formats: str = "wav,mp3,flac,ogg,m4a"
    upload_temp_dir: str = "/tmp/voice-agent-uploads"

    # Rate Limiting
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 60  # requests per minute
    rate_limit_burst: int = 10

    # Caching
    cache_enabled: bool = True
    cache_ttl: int = 3600

    # Logging
    log_level: str = "INFO"
    log_format: str = "json"  # json or text

    # Metrics
    metrics_enabled: bool = True

    # Redis Configuration
    redis_enabled: bool = True
    redis_url: str = "redis://localhost:6379/0"
    redis_max_connections: int = 50
    redis_socket_keepalive: bool = True
    redis_socket_timeout: int = 5

    # Security
    api_key_header: str = "X-API-Key"
    api_key: str = ""  # Optional API key for authentication

    # Observability - OpenTelemetry Tracing
    tracing_enabled: bool = False
    otlp_endpoint: str = "http://localhost:4317"
    otlp_protocol: str = "grpc"  # grpc or http
    trace_sample_rate: float = 0.1  # Sample 10% of traces by default
    service_name: str = "voice-agent"
    service_version: str = "2.1.0"
    environment: str = "production"

    class Config:
        env_file = ".env"
        case_sensitive = False

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins string into list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def allowed_audio_formats_list(self) -> List[str]:
        """Parse allowed audio formats into list."""
        return [fmt.strip().lower() for fmt in self.allowed_audio_formats.split(",")]

    @property
    def max_upload_size_bytes(self) -> int:
        """Get max upload size in bytes."""
        return self.max_upload_size_mb * 1024 * 1024

    def ensure_upload_dir(self):
        """Ensure upload directory exists."""
        os.makedirs(self.upload_temp_dir, exist_ok=True)


settings = Settings()
settings.ensure_upload_dir()
