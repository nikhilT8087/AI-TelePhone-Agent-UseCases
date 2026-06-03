from pathlib import Path

from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict,
)


class Settings(BaseSettings):

    # ─────────────────────────────────────────
    # Twilio
    # ─────────────────────────────────────────

    TWILIO_ACCOUNT_SID: str
    TWILIO_AUTH_TOKEN: str
    TWILIO_FROM_NUMBER: str

    # ─────────────────────────────────────────
    # LiveKit
    # ─────────────────────────────────────────

    LIVEKIT_URL: str
    LIVEKIT_API_KEY: str
    LIVEKIT_API_SECRET: str
    LIVEKIT_SIP_URI: str


    # ─────────────────────────────────────────
    # Mongo
    # ─────────────────────────────────────────

    MONGODB_URL: str = "mongodb://localhost:27017"

    MONGODB_DB_NAME: str = "voice_agent"

    # ─────────────────────────────────────────
    # App
    # ─────────────────────────────────────────

    BASE_URL: str = "http://localhost:8000"

    # ─────────────────────────────────────────
    # Pydantic Config
    # ─────────────────────────────────────────

    model_config = SettingsConfigDict(
        env_file=str(
            Path(__file__).resolve().parent / ".env"
        ),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
