import os
from functools import lru_cache
from pathlib import Path
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from app.services.ai.config import BACKEND

# Also support direct imports outside the FastAPI startup path.
load_dotenv(BACKEND / ".env", override=False)


class SpaceSettings(BaseModel):
    model_path: str | None = None
    classifier_path: str | None = None
    class_name: str = "parking_space"
    detection_threshold: float = Field(default=0.65, gt=0, le=1)
    occupancy_threshold: float = Field(default=0.75, gt=0, le=1)
    association_coverage: float = Field(default=0.25, gt=0, le=1)
    match_iou: float = Field(default=0.55, gt=0, le=1)
    stable_samples: int = Field(default=3, ge=1, le=100)
    persist_seconds: float = Field(default=10, gt=0, le=3600)

    def path(self, value):
        if not value:
            return None
        path = Path(value)
        return path if path.is_absolute() else BACKEND / path


@lru_cache
def space_settings():
    values = {name: os.environ["PARKING_SPACE_" + name.upper()] for name in SpaceSettings.model_fields
              if "PARKING_SPACE_" + name.upper() in os.environ}
    return SpaceSettings.model_validate(values)


def readiness(config):
    detector = config.path(config.model_path)
    classifier = config.path(config.classifier_path)
    return {"detector_configured": detector is not None, "detector_file_present": bool(detector and detector.is_file()),
            "classifier_configured": classifier is not None, "classifier_file_present": bool(classifier and classifier.is_file()),
            "inference_verified": False}
