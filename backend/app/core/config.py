from pathlib import Path
from pydantic import BaseModel, Field
from dotenv import load_dotenv
import os

# Existing process variables take precedence over the backend .env file.
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)


class Settings(BaseModel):
    project_name: str = "SmartPark AI"
    app_env: str = Field(default_factory=lambda: os.getenv("APP_ENV", "development"))
    database_url: str | None = Field(default_factory=lambda: os.getenv("DATABASE_URL") or None, repr=False)
    privacy_recording_retention_days: int = Field(default_factory=lambda: int(os.getenv("PRIVACY_RECORDING_RETENTION_DAYS", "30")), ge=0, le=3650)
    allowed_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


settings = Settings()
