from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    DATABASE_URL: str = "sqlite:///./dq.db"
    SECRET_KEY: str = "dev-secret"
    API_KEY_HEADER: str = "X-API-Key"
    DEFAULT_API_KEY: Optional[str] = None
    groq_api_key: Optional[str] = None  # AI API key via Groq

    class Config:
        env_file = ".env"
        extra = "allow"  # Allow extra environment variables


settings = Settings()
