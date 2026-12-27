import os
from functools import lru_cache
from pathlib import Path
from pydantic import BaseModel, Field

BACKEND = Path(__file__).resolve().parents[3]


class AISettings(BaseModel):
    model_path: str = "models/yolo11n.pt"
    vehicle_classes: str = "car,motorcycle,bus,truck"
    confidence: float = Field(default=0.35, gt=0, le=1)
    processing_fps: float = Field(default=5, gt=0, le=60)
    frame_skip: int = Field(default=1, ge=1, le=100)
    dwell_seconds: float = Field(default=10, gt=0, le=3600)
    motion_ratio: float = Field(default=0.12, gt=0, le=1)
    max_track_gap: float = Field(default=2, gt=0, le=60)
    smoothing_samples: int = Field(default=5, ge=1, le=100)
    persist_seconds: float = Field(default=10, gt=0, le=3600)
    max_upload_mb: int = Field(default=256, ge=1, le=2048)
    max_jobs: int = Field(default=2, ge=1, le=16)
    render_preview: bool = True

    @property
    def weights(self) -> Path:
        path = Path(self.model_path)
        return path if path.is_absolute() else BACKEND / path


@lru_cache
def ai_settings() -> AISettings:
    # config imports dotenv before this module is used by the API.
    values = {name: os.environ["AI_" + name.upper()] for name in AISettings.model_fields
              if "AI_" + name.upper() in os.environ}
    return AISettings.model_validate(values)
