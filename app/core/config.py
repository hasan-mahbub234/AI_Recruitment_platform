
from pydantic_settings import BaseSettings
from pydantic import field_validator
from typing import Optional, List


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application configuration
    APPLICATION_NAME: str = 'AI_INTERVIEW'
    ENVIRONMENT: str
    DEBUG_MODE: bool

    #Database configuration
    DATABASE_URL: str

    #Security configuration
    SECURITY_KEY: str
    JWT_ALGORITHM: str
    ACCESS_TOKEN_EXP: str

    #File storage configuration
    LOCAL_STORAGE: str

    class Config:
        env_file = '.env'
        env_file_encoding = 'utf-8'
        case_sensitive = True


settings = Settings()