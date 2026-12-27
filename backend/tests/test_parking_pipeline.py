from types import SimpleNamespace
from app.services.ai.parking_spaces.config import SpaceSettings
from app.services.ai.parking_spaces.pipeline import ParkingSpacePipeline
from app.services.ai.parking_spaces.types import SpaceDetection, SpaceStatus
from app.services.ai.types import Detection


def test_pipeline_requires_stable_visual_evidence():
    polygon = ((.1, .1), (.4, .1), (.4, .4), (.1, .4))
    segmenter = SimpleNamespace(detect=lambda frame: [SpaceDetection(polygon, .95)])
    classifier = SimpleNamespace(classify=lambda frame, box: ("occupied", .95))
    pipeline = ParkingSpacePipeline(SpaceSettings(stable_samples=2), segmenter=segmenter,
        classifier=classifier, quality=lambda frame, box: 1)
    frame = SimpleNamespace(shape=(100, 100, 3))
    first = pipeline.process(frame, [])[0]
    second = pipeline.process(frame, [])[0]
    assert first.status == SpaceStatus.uncertain
    assert second.status == SpaceStatus.occupied and first.space_id == second.space_id
    moving = Detection(1, "car", .9, (10, 10, 40, 40), False)
    assert pipeline.process(frame, [moving])[0].status == SpaceStatus.uncertain
    assert pipeline.process(frame, [])[0].status == SpaceStatus.uncertain
    segmenter.detect = lambda frame: []
    assert pipeline.process(frame, []) == []


def test_no_classifier_never_invents_occupancy():
    polygon = ((.1, .1), (.4, .1), (.4, .4), (.1, .4))
    segmenter = SimpleNamespace(detect=lambda frame: [SpaceDetection(polygon, .95)])
    pipeline = ParkingSpacePipeline(SpaceSettings(stable_samples=1), segmenter=segmenter)
    item = pipeline.process(SimpleNamespace(shape=(100, 100, 3)), [])[0]
    assert item.status == SpaceStatus.uncertain
    assert item.occupancy_confidence is None
