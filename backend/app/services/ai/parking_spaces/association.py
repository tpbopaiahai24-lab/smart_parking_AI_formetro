from app.services.ai.types import Detection
from app.services.ai.parking_spaces.geometry import Polygon, box_coverage


def associated_vehicles(polygon: Polygon, vehicles: list[Detection], width: int, height: int,
                        min_coverage: float) -> list[Detection]:
    if width <= 0 or height <= 0:
        raise ValueError("Invalid frame size")
    result = []
    for vehicle in vehicles:
        x1, y1, x2, y2 = vehicle.box
        box = (max(0, min(1, x1 / width)), max(0, min(1, y1 / height)),
               max(0, min(1, x2 / width)), max(0, min(1, y2 / height)))
        if box[2] > box[0] and box[3] > box[1] and box_coverage(polygon, box) >= min_coverage:
            result.append(vehicle)
    return result
