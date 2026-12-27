"""Read-only research results and reproducible parking simulations."""
import csv
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query

from experiments.parking_simulation import assignment_demo, pricing_simulation, simulate_search

router = APIRouter(prefix="/api/v1/research", tags=["research experiments"])
DATASETS = Path(__file__).resolve().parents[3] / "datasets"


@router.get("/summary")
def research_summary(drivers: int = Query(default=500, ge=25, le=5000), seed: int = Query(default=7, ge=0, le=2**31-1),
                     elasticity: float = Query(default=.35, ge=0, le=1.5), capacity: int = Query(default=100, ge=10, le=10000)):
    """Return simulation outputs and the checked-in Melbourne holdout metrics."""
    try:
        summary = json.loads((DATASETS / "melbourne-queen-street-2019-summary.json").read_text(encoding="utf-8"))
        with (DATASETS / "melbourne-queen-street-model-results.csv").open(encoding="utf-8", newline="") as source:
            models = list(csv.DictReader(source))
    except (OSError, ValueError) as exc:
        raise HTTPException(503, "Research result files are unavailable.") from exc
    return {
        "simulations": {
            "search": simulate_search(drivers, seed),
            "fair_assignment": assignment_demo(seed),
            "pricing": pricing_simulation(seed=seed, capacity=capacity, elasticity=elasticity),
            "notice": "Illustrative simulation only; assumptions are not field measurements.",
        },
        "melbourne": {
            "street": summary["street"], "year": 2019,
            "sample_count": summary["sample_count"], "observed_bays": summary["unique_bays_with_valid_events"],
            "source_records_scanned": summary["source_records_scanned"],
            "models": [{key: (float(value) if key != "Model" else value) for key, value in row.items()} for row in models],
            "notice": "One street-level event series. Persistence led the trained models on this holdout; weather did not help consistently.",
        },
        "camera_robustness": {
            "conditions": ["clean", "night", "rain", "shadow", "glare"],
            "notice": "Existing stress tests use generated scenes. Real CCTV validation still needs annotated day/night and weather footage.",
        },
    }
