import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    APP_NAME: str = "Graduated Autonomy Engine"
    VERSION: str = "1.0.0"
    DEBUG: bool = True
    DATABASE_URL: str = "sqlite:///./gae.db"
    SECRET_KEY: str = secrets.token_urlsafe(32)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
