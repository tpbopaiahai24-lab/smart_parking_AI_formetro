"""Summarize the supplied Melbourne on-street bay location inventory.

Run from the project root:
  python backend/experiments/melbourne_inventory.py

This source has bay locations and metadata, not occupied/free observations. The
output is therefore an inventory, never a forecast training dataset.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def summarize(source: Path):
    groups = defaultdict(lambda: {"description": "", "rows": 0, "kerbside_ids": set(),
        "missing_kerbside_ids": 0, "latitude_sum": 0.0, "longitude_sum": 0.0,
        "last_updated_min": None, "last_updated_max": None})
    ids = set(); duplicate_id_rows = 0; row_count = 0; dates = []
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"RoadSegmentID", "KerbsideID", "RoadSegmentDescription", "Latitude", "Longitude", "LastUpdated"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"CSV is missing required columns: {sorted(missing)}")
        for row in reader:
            segment = row["RoadSegmentID"].strip()
            if not segment: continue
            try: lat, lon = float(row["Latitude"]), float(row["Longitude"])
            except (TypeError, ValueError): continue
            group = groups[segment]
            group["description"] = row["RoadSegmentDescription"].strip()
            group["rows"] += 1; group["latitude_sum"] += lat; group["longitude_sum"] += lon
            kid = row["KerbsideID"].strip()
            if kid:
                if kid in ids: duplicate_id_rows += 1
                ids.add(kid); group["kerbside_ids"].add(kid)
            else: group["missing_kerbside_ids"] += 1
            value = row["LastUpdated"].strip()
            try:
                stamp = date.fromisoformat(value); dates.append(stamp)
                group["last_updated_min"] = min(group["last_updated_min"], stamp) if group["last_updated_min"] else stamp
                group["last_updated_max"] = max(group["last_updated_max"], stamp) if group["last_updated_max"] else stamp
            except ValueError: pass
            row_count += 1
    if not row_count: raise ValueError("No valid bay-location rows were found.")
    rows = []
    for segment, g in groups.items():
        rows.append({"road_segment_id": segment, "road_segment_description": g["description"],
            "inventory_records": g["rows"], "identified_kerbside_ids": len(g["kerbside_ids"]),
            "missing_kerbside_ids": g["missing_kerbside_ids"],
            "centroid_latitude": round(g["latitude_sum"] / g["rows"], 7),
            "centroid_longitude": round(g["longitude_sum"] / g["rows"], 7),
            "last_updated_min": g["last_updated_min"].isoformat() if g["last_updated_min"] else "",
            "last_updated_max": g["last_updated_max"].isoformat() if g["last_updated_max"] else ""})
    rows.sort(key=lambda x: (-x["inventory_records"], x["road_segment_id"]))
    summary = {"source_file": source.name, "location_records": row_count,
        "road_segments": len(rows), "identified_kerbside_ids": len(ids),
        "missing_kerbside_id_records": sum(x["missing_kerbside_ids"] for x in rows),
        "duplicate_kerbside_id_rows_after_first_occurrence": duplicate_id_rows,
        "last_updated_min": min(dates).isoformat() if dates else None,
        "last_updated_max": max(dates).isoformat() if dates else None,
        "occupancy_status_present": False, "time_series_present": False,
        "forecast_evaluation_possible": False}
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "datasets/on-street-parking-bays.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "datasets/melbourne-segment-inventory.csv")
    parser.add_argument("--summary", type=Path, default=ROOT / "datasets/melbourne-inventory-summary.json")
    args = parser.parse_args()
    rows, summary = summarize(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True); args.summary.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0])); writer.writeheader(); writer.writerows(rows)
    args.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print(f"segment inventory: {args.output}")


if __name__ == "__main__": main()
