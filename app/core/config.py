from functools import cached_property

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables (and `.env` locally)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        # .env is shared with docker compose (POSTGRES_* etc.), so ignore keys we don't use.
        extra="ignore",
    )

    # Application
    APPLICATION_NAME: str = "AI_INTERVIEW"
    ENVIRONMENT: str = "DEVELOPMENT"
    DEBUG_MODE: bool = False
    LOG_LEVEL: str = "INFO"
    CORS_ORIGINS: list[str] = Field(default_factory=list)

    # Database
    DATABASE_URL: str
    TEST_DATABASE_URL: str | None = None

    # Security
    SECRET_KEY: str = Field(min_length=32)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, gt=0)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, gt=0)

    # File storage
    LOCAL_STORAGE: str = "storage"

    @cached_property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.upper() == "PRODUCTION"

    @model_validator(mode="after")
    def _check_production_safety(self) -> "Settings":
        if self.is_production and self.DEBUG_MODE:
            raise ValueError("DEBUG_MODE must be False when ENVIRONMENT=PRODUCTION")
        return self


settings = Settings()
