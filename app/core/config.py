"""
Configuration management using Pydantic settings.

Loads configuration from environment variables with validation.
"""

from functools import lru_cache
from typing import Any, List, Optional

from pydantic import Field, PostgresDsn, RedisDsn, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.

    IMPORTANT: .env file is the single source of truth for all configuration.
    Default values here are fallbacks ONLY and should match .env.example.

    Configuration Priority:
    1. Environment variables (highest)
    2. .env file
    3. Default values in this file (lowest)
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_parse_none_str="null",  # Treat "null" string as None
    )

    # Application
    app_name: str = Field(default="RAG API", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    debug: bool = Field(default=False, description="Debug mode")
    log_level: str = Field(default="INFO", description="Logging level")

    # API
    api_v1_prefix: str = Field(default="/api/v1", description="API v1 prefix")
    api_base_url: Optional[str] = Field(default=None, description="API base URL for webhooks (e.g., https://api.example.com)")

    # CORS
    backend_cors_origins: str | List[str] = Field(
        default="http://localhost:3000,http://localhost:5173",
        description="Allowed CORS origins (comma-separated string or JSON array)",
    )
    cors_allow_credentials: bool = Field(default=True, description="Allow credentials in CORS")
    cors_allow_methods: List[str] = Field(default=["*"], description="Allowed HTTP methods")
    cors_allow_headers: List[str] = Field(default=["*"], description="Allowed HTTP headers")
    cors_expose_headers: List[str] = Field(
        default=["X-Request-ID", "X-API-Version", "X-RateLimit-Limit", "X-RateLimit-Remaining", "X-RateLimit-Reset"],
        description="Headers exposed to browser"
    )
    cors_max_age: int = Field(default=600, description="CORS preflight cache duration (seconds)")

    @field_validator("backend_cors_origins", mode="after")
    @classmethod
    def assemble_cors_origins(cls, v: str | List[str]) -> List[str]:
        """Parse CORS origins from string or list."""
        if v is None or v == "":
            return ["http://localhost:3000", "http://localhost:5173"]
        if isinstance(v, str):
            if v.strip().startswith("["):
                # It's a JSON array string, parse it
                import json
                return json.loads(v)
            # Comma-separated string
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return v
        raise ValueError(f"Invalid type for backend_cors_origins: {type(v)}")

    # Database
    postgres_server: str = Field(default="localhost", description="PostgreSQL server")
    postgres_port: int = Field(default=5432, description="PostgreSQL port")
    postgres_user: str = Field(default="ragfactory", description="PostgreSQL user")
    postgres_password: str = Field(default="ragfactory", description="PostgreSQL password")
    postgres_db: str = Field(default="rag_factory_db", description="PostgreSQL database")

    # Database Pool Settings
    db_pool_size: int = Field(default=10, description="Database connection pool size")
    db_max_overflow: int = Field(default=20, description="Max overflow connections")
    db_pool_recycle: int = Field(default=3600, description="Pool recycle time (seconds)")
    db_pool_pre_ping: bool = Field(default=True, description="Enable pool pre-ping")
    db_echo: bool = Field(default=False, description="Echo SQL statements")

    @property
    def database_url(self) -> str:
        """Construct PostgreSQL database URL."""
        return (
            f"postgresql+psycopg2://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_server}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def async_database_url(self) -> str:
        """Construct async PostgreSQL database URL."""
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_server}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    # redis_host: str = Field(default="redis", description="Redis host")
    # redis_port: int = Field(default=6379, description="Redis port")
    # redis_db: int = Field(default=0, description="Redis database")
    # redis_password: Optional[str] = Field(default=None, description="Redis password")

    # @property
    # def redis_url(self) -> str:
    #     """Construct Redis URL."""
    #     if self.redis_password:
    #         return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
    #     return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # Celery (Database-based - NO Redis)
    celery_broker_url: Optional[str] = Field(default=None, description="Celery broker URL")
    celery_result_backend: Optional[str] = Field(default=None, description="Celery result backend")

    @property
    def celery_broker(self) -> str:
        """Get Celery broker URL (Database-based)."""
        if self.celery_broker_url:
            return self.celery_broker_url
        # Use database as broker
        return (
            f"sqla+postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_server}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def celery_backend(self) -> str:
        """Get Celery result backend URL (Database-based)."""
        if self.celery_result_backend:
            return self.celery_result_backend
        # Use database as result backend
        return (
            f"db+postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_server}:{self.postgres_port}/{self.postgres_db}"
        )

    # Storage Configuration
    storage_backend: str = Field(default="minio", description="Storage backend: minio or s3")
    
    # MinIO Configuration (Development)
    minio_endpoint: str = Field(default="localhost:9000", description="MinIO endpoint")
    minio_access_key: str = Field(default="minioadmin", description="MinIO access key")
    minio_secret_key: str = Field(default="minioadmin123", description="MinIO secret key")
    minio_bucket: str = Field(default="documents", description="MinIO bucket name")
    minio_secure: bool = Field(default=False, description="Use HTTPS for MinIO")
    
    # S3 Configuration (Production)
    s3_endpoint: str = Field(default="s3.amazonaws.com", description="S3 endpoint")
    s3_access_key: str = Field(default="", description="S3 access key")
    s3_secret_key: str = Field(default="", description="S3 secret key")
    s3_bucket: str = Field(default="rag-documents", description="S3 bucket name")
    s3_region: str = Field(default="us-east-1", description="S3 region")
    s3_secure: bool = Field(default=True, description="Use HTTPS for S3")

    # Authentication Configuration
    api_key_prefix: str = Field(default="rag_", description="API key prefix")
    api_key_length: int = Field(default=48, description="API key length")
    disable_auth: bool = Field(default=False, description="Disable authentication (development only)")
    super_admin_api_key: Optional[str] = Field(
        default=None,
        description="Super admin API key for project creation and management"
    )

    # Legacy JWT/Security (for migration compatibility)
    secret_key: str = Field(
        default="your-secret-key-change-in-production",
        description="Secret key for JWT",
    )
    algorithm: str = Field(default="HS256", description="JWT algorithm")
    access_token_expire_minutes: int = Field(
        default=30,
        description="Access token expiration (minutes)",
    )

    # Embedding Configuration
    embedding_provider: str = Field(
        default="sentence-transformers",
        description="Embedding provider: sentence-transformers, openai, custom",
    )
    embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2",
        description="Embedding model name",
    )
    vector_dimensions: int = Field(default=384, description="Vector embedding dimensions")
    
    # Document Processing Configuration
    default_chunk_size: int = Field(default=750, description="Default text chunk size")
    default_chunk_overlap: int = Field(default=75, description="Default text chunk overlap")
    default_chunking_strategy: str = Field(default="semantic", description="Default chunking strategy")
    max_file_size_mb: int = Field(default=50, description="Maximum file size in MB")
    allowed_file_types: str = Field(default="pdf,txt,docx,md", description="Allowed file types")
    
    # Legacy chunk settings (for backward compatibility)
    @property
    def chunk_size(self) -> int:
        return self.default_chunk_size
    
    @property
    def chunk_overlap(self) -> int:
        return self.default_chunk_overlap

    # LLM Configuration
    llm_provider: str = Field(default="gemini", description="LLM provider: gemini, openai, anthropic")
    llm_model: str = Field(default="gemini-2.5-flash", description="LLM model name")
    llm_temperature: float = Field(default=0.7, description="LLM temperature")
    llm_max_tokens: int = Field(default=1000, description="LLM max tokens")
    
    # LLM API Keys
    google_api_key: Optional[str] = Field(default=None, description="Google API key for Gemini")
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    anthropic_api_key: Optional[str] = Field(default=None, description="Anthropic API key")
    
    # Multi-Agent Configuration
    enable_multi_agent: bool = Field(default=True, description="Enable multi-agent system")
    frontliner_temperature: float = Field(default=0.3, description="Frontliner agent temperature")
    expert_temperature: float = Field(default=0.3, description="Expert agent temperature")
    ambiguity_threshold: float = Field(default=0.7, description="Ambiguity detection threshold")
    clarification_max_attempts: int = Field(default=2, description="Max clarification attempts")
    expert_top_k: int = Field(default=5, description="Expert agent top K results")
    expert_min_similarity: float = Field(default=0.7, description="Expert agent min similarity")
    
    # Conversation Configuration
    conversation_history_limit: int = Field(default=10, description="Conversation history limit")
    conversation_timeout_hours: int = Field(default=24, description="Conversation timeout in hours")
    
    # Platform Integration Configuration
    telegram_bot_token: Optional[str] = Field(default=None, description="Telegram bot token")
    telegram_webhook_url: Optional[str] = Field(default=None, description="Telegram webhook URL")
    telegram_webhook_secret: Optional[str] = Field(default=None, description="Telegram webhook secret token")
    whatsapp_api_token: Optional[str] = Field(default=None, description="WhatsApp API token")
    whatsapp_phone_number_id: Optional[str] = Field(default=None, description="WhatsApp phone number ID")
    whatsapp_webhook_url: Optional[str] = Field(default=None, description="WhatsApp webhook URL")
    whatsapp_verify_token: Optional[str] = Field(default=None, description="WhatsApp verify token")
    
    # RAG Generation Configuration
    rag_top_k: int = Field(default=5, description="RAG top K results")
    rag_min_similarity: float = Field(default=0.7, description="RAG min similarity threshold")
    rag_prompt_template: str = Field(default="default", description="RAG prompt template")

    # Rate Limiting Configuration
    rate_limit_enabled: bool = Field(default=True, description="Enable rate limiting")
    rate_limit_per_minute: int = Field(default=60, description="API rate limit per minute")
    rate_limit_upload_per_hour: int = Field(default=10, description="Upload rate limit per hour")
    rate_limit_search_per_minute: int = Field(default=20, description="Search rate limit per minute")
    
    # Security Configuration
    enable_security_headers: bool = Field(default=True, description="Enable security headers")
    
    # Monitoring and Health Checks
    health_check_timeout: int = Field(default=5, description="Health check timeout in seconds")


@lru_cache
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Returns:
        Settings: Application settings
    """
    return Settings()


# Export settings instance
settings = get_settings()
