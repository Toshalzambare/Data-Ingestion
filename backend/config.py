"""
Centralized Configuration Management for RAG Knowledge Hub

This module provides a single source of truth for all configuration values.
It uses Pydantic Settings for type validation and environment variable loading.

Usage:
    from config import settings

    # Access any config value
    db_url = settings.database_url
    redis_url = settings.redis_url
"""

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field, computed_field
from functools import lru_cache
from typing import Literal, Optional
import secrets


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    Environment variables can be set in:
    - .env.config (non-sensitive configuration)
    - .env.secrets (sensitive secrets - never commit!)
    - System environment variables (highest priority)
    """

    model_config = SettingsConfigDict(
        env_file=(".env.config", ".env.secrets", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ===========================================
    # ENVIRONMENT & GENERAL
    # ===========================================
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    app_name: str = "RAG Knowledge Hub"
    app_version: str = "1.0.0"
    workers: int = Field(default=2, ge=1, le=32)
    celery_workers: int = Field(default=2, ge=1, le=32)

    # ===========================================
    # DATABASE (PostgreSQL)
    # ===========================================
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"
    postgres_db: str = "data_ingestion"
    postgres_host: str = "localhost"
    postgres_port: int = 5432

    # Connection pool settings
    db_pool_size: int = Field(default=50, ge=5, le=100)
    db_max_overflow: int = Field(default=100, ge=10, le=200)
    db_pool_timeout: int = Field(default=30, ge=10, le=120)
    db_pool_recycle: int = Field(default=3600, ge=300, le=7200)

    # ===========================================
    # REDIS
    # ===========================================
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""
    redis_db: int = 0
    redis_celery_db: int = 1
    redis_result_db: int = 2

    # ===========================================
    # MINIO (Object Storage)
    # ===========================================
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket_name: str = "documents"
    minio_secure: bool = False

    # ===========================================
    # QDRANT (Vector Database)
    # ===========================================
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_api_key: Optional[str] = None

    # Collection names
    text_collection_name: str = "sources_text"
    media_collection_name: str = "sources_media"

    # ===========================================
    # LLM CONFIGURATION
    # ===========================================
    llm_provider: Literal["openai", "anthropic", "google", "ollama"] = "openai"

    # OpenAI
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_embedding_model: str = "text-embedding-3-small"

    # Anthropic
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-haiku-20240307"

    # Google
    google_api_key: str = ""
    google_model: str = "gemini-1.5-flash"

    # Ollama (for local development)
    ollama_host: str = "localhost"
    ollama_port: int = 11434
    ollama_model: str = "llama3:8b"

    # ===========================================
    # SECURITY & AUTHENTICATION
    # ===========================================
    jwt_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 60 * 24  # 24 hours
    jwt_refresh_token_expire_days: int = 30

    encryption_key: str = ""
    session_secret_key: str = Field(default_factory=lambda: secrets.token_urlsafe(32))

    # ===========================================
    # OAUTH - GOOGLE
    # ===========================================
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"
    google_connector_redirect_uri: str = "http://localhost:8000/auth/connectors/callback"

    # ===========================================
    # OAUTH - MICROSOFT
    # ===========================================
    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant_id: str = "common"
    microsoft_redirect_uri: str = "http://localhost:8000/auth/microsoft/callback"

    # ===========================================
    # URLS
    # ===========================================
    backend_url: str = "http://localhost:8000"
    frontend_url: str = "http://localhost:3000"

    # ===========================================
    # SMTP (Email)
    # ===========================================
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    from_email: str = ""

    # ===========================================
    # CORS
    # ===========================================
    cors_origins: str = "http://localhost:3000,http://localhost:80"

    # ===========================================
    # COMPUTED PROPERTIES
    # ===========================================

    @computed_field
    @property
    def database_url(self) -> str:
        """Generate PostgreSQL connection URL."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def async_database_url(self) -> str:
        """Generate async PostgreSQL connection URL."""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @computed_field
    @property
    def redis_url(self) -> str:
        """Generate Redis connection URL."""
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_db}"

    @computed_field
    @property
    def celery_broker_url(self) -> str:
        """Generate Celery broker URL."""
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_celery_db}"

    @computed_field
    @property
    def celery_result_backend(self) -> str:
        """Generate Celery result backend URL."""
        auth = f":{self.redis_password}@" if self.redis_password else ""
        return f"redis://{auth}{self.redis_host}:{self.redis_port}/{self.redis_result_db}"

    @computed_field
    @property
    def qdrant_url(self) -> str:
        """Generate Qdrant connection URL."""
        return f"http://{self.qdrant_host}:{self.qdrant_port}"

    @computed_field
    @property
    def ollama_api_url(self) -> str:
        """Generate Ollama API URL."""
        return f"http://{self.ollama_host}:{self.ollama_port}/api/generate"

    @computed_field
    @property
    def minio_endpoint_url(self) -> str:
        """Generate MinIO endpoint (without protocol)."""
        return self.minio_endpoint

    @computed_field
    @property
    def cors_origins_list(self) -> list[str]:
        """Parse CORS origins into a list."""
        return [origin.strip() for origin in self.cors_origins.split(",")]

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.environment == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development."""
        return self.environment == "development"

    def get_llm_api_key(self) -> str:
        """Get the API key for the configured LLM provider."""
        provider_keys = {
            "openai": self.openai_api_key,
            "anthropic": self.anthropic_api_key,
            "google": self.google_api_key,
            "ollama": "",  # Ollama doesn't need an API key
        }
        return provider_keys.get(self.llm_provider, "")

    def get_llm_model(self) -> str:
        """Get the model name for the configured LLM provider."""
        provider_models = {
            "openai": self.openai_model,
            "anthropic": self.anthropic_model,
            "google": self.google_model,
            "ollama": self.ollama_model,
        }
        return provider_models.get(self.llm_provider, self.openai_model)


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Uses LRU cache to ensure settings are only loaded once.
    Call get_settings.cache_clear() to reload settings.
    """
    return Settings()


# Global settings instance for easy import
settings = get_settings()


# ===========================================
# HELPER FUNCTIONS
# ===========================================

def reload_settings() -> Settings:
    """
    Reload settings from environment.
    Useful for testing or dynamic configuration updates.
    """
    get_settings.cache_clear()
    return get_settings()


def print_settings_summary():
    """Print a summary of current settings (hiding secrets)."""
    s = settings
    print(f"""
╔══════════════════════════════════════════════════════════════╗
║                RAG Knowledge Hub - Configuration             ║
╠══════════════════════════════════════════════════════════════╣
║ Environment: {s.environment:<47} ║
║ Debug Mode:  {str(s.debug):<47} ║
╠══════════════════════════════════════════════════════════════╣
║ Database:    {s.postgres_host}:{s.postgres_port}/{s.postgres_db:<30} ║
║ Redis:       {s.redis_host}:{s.redis_port:<40} ║
║ MinIO:       {s.minio_endpoint:<47} ║
║ Qdrant:      {s.qdrant_host}:{s.qdrant_port:<40} ║
╠══════════════════════════════════════════════════════════════╣
║ LLM Provider: {s.llm_provider:<46} ║
║ LLM Model:    {s.get_llm_model():<46} ║
╠══════════════════════════════════════════════════════════════╣
║ Backend URL:  {s.backend_url:<46} ║
║ Frontend URL: {s.frontend_url:<46} ║
╚══════════════════════════════════════════════════════════════╝
    """)
