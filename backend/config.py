from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    """Application settings."""

    # API Keys
    anthropic_api_key: str = ""
    openai_api_key: str = ""

    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000

    # CORS Settings
    cors_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    # LLM Configuration
    llm_provider: str = "anthropic"
    llm_model: str = "claude-3-5-sonnet-20241022"
    max_tokens: int = 1024

    # TTS Configuration
    tts_provider: str = "gtts"
    tts_language: str = "en"

    class Config:
        env_file = ".env"
        case_sensitive = False

    @property
    def cors_origins_list(self) -> List[str]:
        """Parse CORS origins string into list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]


settings = Settings()
