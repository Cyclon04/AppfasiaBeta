from typing import Any, Union
from pathlib import Path
from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    DEBUG: bool = True
    VERSION: str = "0.4.0"

    # API Routing
    API_V1_STR: str = "/api/v1"
    PROJECT_NAME: str = "Appfasia CRE - cortex-service"
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    # Authentication (Strict JWT Bearer Authentication)
    SECRET_KEY: str = "dev-secret-key-change-in-production-appfasia-cre"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days
    CORS_ORIGINS: Union[list[str], str] = [
        "http://localhost:8081",
        "http://127.0.0.1:8081",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:19006",
        "http://127.0.0.1:19006",
    ]

    @field_validator("CORS_ORIGINS")
    @classmethod
    def assemble_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            if v.startswith("[") and v.endswith("]"):
                import json
                try:
                    return json.loads(v)
                except Exception:
                    pass
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, (list, tuple)):
            return [str(i) for i in v]
        return []

    # Database
    POSTGRES_SERVER: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "appfasia_user"
    POSTGRES_PASSWORD: str = "appfasia_password"
    POSTGRES_DB: str = "appfasia_cre"
    DATABASE_URL: str = (
        "postgresql+asyncpg://appfasia_user:appfasia_password@localhost:5432/appfasia_cre"
    )

    # Redis
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_URL: str = "redis://localhost:6379/0"

    # LLM Settings (Gemini) + Failover Chains
    GEMINI_API_KEY: str = "mock-api-key-for-development"
    GEMINI_FLASH_LITE_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_FLASH_LITE_FALLBACK_MODELS: list[str] = [
        "gemini-3.1-flash-lite",
        "gemini-2.5-flash-lite",
        "gemini-2.5-flash",
    ]
    GEMINI_FLASH_MODEL: str = "gemini-3.8-flash"
    GEMINI_FLASH_FALLBACK_MODELS: list[str] = [
        "gemini-2.5-flash",
        "gemini-3.5-flash-lite",
    ]
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"
    GEMINI_EMBEDDING_FALLBACK_MODELS: list[str] = [
        "text-embedding-004",
    ]

    # Production Directories
    BASE_DIR: Path = Path(__file__).resolve().parent.parent.parent
    STATIC_ASSETS_DIR: Path = BASE_DIR / "assets"
    UPLOADS_DIR: Path = BASE_DIR / "uploads"

    @model_validator(mode="after")
    def _derive_urls_and_security_defaults(self) -> "Settings":
        if "DATABASE_URL" not in self.model_fields_set and any(
            field in self.model_fields_set
            for field in (
                "POSTGRES_SERVER",
                "POSTGRES_PORT",
                "POSTGRES_USER",
                "POSTGRES_PASSWORD",
                "POSTGRES_DB",
            )
        ):
            self.DATABASE_URL = (
                f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
                f"@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
            )

        if "REDIS_URL" not in self.model_fields_set and any(
            field in self.model_fields_set for field in ("REDIS_HOST", "REDIS_PORT")
        ):
            self.REDIS_URL = f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"

        if (
            self.ENVIRONMENT.strip().lower() == "production"
            and self.SECRET_KEY == "dev-secret-key-change-in-production-appfasia-cre"
        ):
            raise ValueError("Default SECRET_KEY is forbidden when ENVIRONMENT=production")

        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
