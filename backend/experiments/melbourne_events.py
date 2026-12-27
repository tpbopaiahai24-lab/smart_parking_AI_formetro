"""Stream Melbourne parking events into a 10-minute street occupancy series.

Example:
  python backend/experiments/melbourne_events.py --street "QUEEN STREET" --output datasets/melbourne-queen-street-2019.csv

The source ZIP is the City of Melbourne 2019 sensor-event archive. Processing is
streamed; the 7.4 GB CSV inside the ZIP is never expanded to disk.
"""
from __future__ import annotations

import argparse
import csv
import json
import zipfile
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
import io

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ARCHIVE = ROOT.parent.parent / "work" / "melbourne-2019-events.zip"
START = datetime(2019, 1, 1)
END = datetime(2020, 1, 1)
STEP_SECONDS = 600


def parse_time(value):
    return datetime.strptime(value.strip(), "%d/%m/%Y %I:%M:%S %p")


def ceil_bin(value):
    return (value + STEP_SECONDS - 1) // STEP_SECONDS


def derive(archive: Path, street: str):
    intervals = defaultdict(list)
    scanned = matched = valid_present = invalid = 0
    wanted = street.strip().casefold()
    with zipfile.ZipFile(archive) as bundle:
        csv_name = next((name for name in bundle.namelist() if name.lower().endswith(".csv") and not name.startswith("__MACOSX/")), None)
        if not csv_name: raise ValueError("Archive contains no CSV member")
        with bundle.open(csv_name) as raw:
            text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            reader = csv.reader(text)
            header = next(reader)
            index = {name.strip().casefold(): i for i, name in enumerate(header)}
            required = ("streetname", "vehiclepresent", "arrivaltime", "departuretime")
            missing = [name for name in required if name not in index]
            if missing: raise ValueError(f"Source CSV is missing columns: {missing}")
            bay_index = index.get("bayid", index.get("deviceid"))
            if bay_index is None: raise ValueError("Source CSV has no BayId or DeviceId")
            for row in reader:
                scanned += 1
                if len(row) <= max(index[x] for x in required): continue
                if scanned % 5_000_000 == 0: print(f"scanned {scanned:,} records; selected {matched:,}", flush=True)
                if row[index["streetname"]].strip().casefold() != wanted: continue
                matched += 1
                if row[index["vehiclepresent"]].strip().casefold() not in ("true", "1", "yes"): continue
                bay = row[bay_index].strip()
                if not bay: invalid += 1; continue
                try:
                    arrival = parse_time(row[index["arrivaltime"]]); departure = parse_time(row[index["departuretime"]])
                except (ValueError, TypeError): invalid += 1; continue
                if departure <= arrival or departure <= START or arrival >= END:
                    invalid += 1; continue
                start_sec = max(0, int((arrival-START).total_seconds()))
                end_sec = min(int((END-START).total_seconds()), int((departure-START).total_seconds()))
                if end_sec <= start_sec: invalid += 1; continue
                intervals[bay].append((start_sec, end_sec)); valid_present += 1
    bin_count = int((END-START).total_seconds() // STEP_SECONDS)
    changes = defaultdict(int)
    merged_count = 0
    for sessions in intervals.values():
        sessions.sort()
        merged = []
        for start, end in sessions:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else: merged.append((start, end))
        merged_count += len(merged)
        for start, end in merged:
            changes[min(bin_count, ceil_bin(start))] += 1
            changes[min(bin_count, ceil_bin(end))] -= 1
    capacity = len(intervals)
    result = []
    occupied = 0
    for bin_id in range(bin_count):
        occupied += changes[bin_id]
        result.append((START + timedelta(seconds=bin_id*STEP_SECONDS), max(0, min(capacity, occupied)), capacity))
    metadata = {"source_archive": archive.name, "street": street, "source_records_scanned": scanned,
        "street_records": matched, "vehicle_present_records_valid": valid_present,
        "invalid_or_nonpresent_records_excluded": matched-valid_present,
        "unique_bays_with_valid_events": capacity, "overlapping_bay_intervals_merged": valid_present-merged_count,
        "time_step_minutes": 10, "sample_count": len(result),
        "method": "VehiclePresent=true intervals, merged per BayId (fallback DeviceId), occupancy sampled at 10-minute boundaries and capped at observed bay count.",
        "date_range_start_local": START.isoformat(), "date_range_end_exclusive_local": END.isoformat()}
    return result, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--street", default="QUEEN STREET")
    parser.add_argument("--output", type=Path, default=ROOT / "datasets/melbourne-queen-street-2019.csv")
    parser.add_argument("--summary", type=Path, default=ROOT / "datasets/melbourne-queen-street-2019-summary.json")
    args = parser.parse_args()
    if not args.archive.is_file(): parser.error(f"source archive not found: {args.archive}")
    series, meta = derive(args.archive, args.street)
    if not meta["unique_bays_with_valid_events"]: raise SystemExit("No valid vehicle-present events found for the requested street")
    args.output.parent.mkdir(parents=True, exist_ok=True); args.summary.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output); writer.writerow(["timestamp", "occupied", "total"])
        for at, occupied, total in series: writer.writerow([at.isoformat(sep=" "), occupied, total])
    args.summary.write_text(json.dumps(meta, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(meta, indent=2)); print(f"time series: {args.output}")


if __name__ == "__main__": main()
