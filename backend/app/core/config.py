import os
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "THE MISSING CONTEXT - Document Understanding Layer"
    API_V1_STR: str = "/api/v1"
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")  # "development", "staging", "production"
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:8000",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:8000",
    ]
    
    # Database
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL", 
        "sqlite+aiosqlite:///./missing_context.db"
    )
    # Sync database URL for migrations or sync drivers if needed
    SYNC_DATABASE_URL: str = os.getenv(
        "SYNC_DATABASE_URL",
        "sqlite:///./missing_context.db"
    )

    # Ingestion Configuration
    MAX_FILE_SIZE_BYTES: int = 25 * 1024 * 1024  # 25 MB max upload limit
    ALLOWED_EXTENSIONS: List[str] = [
        "pdf", "docx", "csv", "txt", "json", "md", "log"
    ]
    
    # Chunking Configuration
    DEFAULT_CHUNK_SIZE: int = 1000
    DEFAULT_CHUNK_OVERLAP: int = 150
    MIN_CHUNK_SIZE: int = 100
    
    # Storage Configuration (Local fallback or Supabase Storage)
    STORAGE_LOCAL_DIR: str = os.getenv("STORAGE_LOCAL_DIR", "./storage_data")
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")
    SUPABASE_BUCKET: str = os.getenv("SUPABASE_BUCKET", "documents")

    # Parser version
    PARSER_VERSION: str = "1.0.0"

    # Layer 3 - LLM & Extraction Configuration
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "mock")  # "mock", "gemini", "openai", "anthropic"
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gemini-2.5-flash")
    LLM_TEMPERATURE: float = 0.0
    LLM_MAX_TOKENS: int = 4096
    LLM_TIMEOUT_SECONDS: int = 60
    LLM_MAX_RETRIES: int = 3
    EXTRACTION_PROMPT_VERSION: str = "1.0.0"
    USE_MOCK_LLM: bool = os.getenv("USE_MOCK_LLM", "false").lower() == "true"

    # Security & Auth Configuration
    JWT_SECRET_KEY: str = os.getenv("JWT_SECRET_KEY", "")
    TRUSTED_API_KEYS: str = os.getenv("TRUSTED_API_KEYS", "")
    LOCAL_DEMO_MODE: bool = os.getenv("LOCAL_DEMO_MODE", "true" if os.getenv("ENVIRONMENT", "development").lower() != "production" else "false").lower() == "true"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow"
    )


settings = Settings()
