class ParkingModelError(ValueError):
    """Safe, actionable checkpoint initialization error."""


def load_yolo(path, description):
    if not path or not path.is_file():
        raise ParkingModelError(f"Parking {description} weights are unavailable.")
    try:
        from ultralytics import YOLO
        return YOLO(str(path))
    except Exception:
        # Model loading errors can contain local paths or library details.
        raise ParkingModelError(f"Parking {description} checkpoint could not be loaded.") from None
