"""Aggregate per-bay Melbourne CSV exports into the experiment's lot-level format.

Example from the legacy-prototype directory:
  python forecast/melbourne_loader.py source.csv lot.csv --timestamp timestamp --bay bay_id --status status --floor floor

The data export is not included. Pass the real dataset's column names and values.
"""
import argparse
import pandas as pd


def aggregate(source, timestamp, bay, status, floor=None, occupied_values=("occupied", "1", "true")):
    frame = pd.read_csv(source)
    required = {timestamp, bay, status}
    if floor: required.add(floor)
    missing = required - set(frame.columns)
    if missing: raise ValueError(f"missing source columns: {sorted(missing)}")
    frame["timestamp"] = pd.to_datetime(frame[timestamp], errors="coerce", utc=True)
    frame = frame.dropna(subset=["timestamp", bay, status]).copy()
    states = frame[status].astype(str).str.strip().str.lower()
    occupied = {str(v).strip().lower() for v in occupied_values}
    frame["occupied"] = states.isin(occupied).astype(int)
    keys = ["timestamp"] + ([floor] if floor else [])
    grouped = frame.groupby(keys, dropna=False).agg(occupied=("occupied", "sum"), total=(bay, "nunique")).reset_index()
    grouped = grouped.rename(columns={floor: "floor"}) if floor else grouped
    return grouped.sort_values("timestamp")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source"); ap.add_argument("output")
    ap.add_argument("--timestamp", required=True); ap.add_argument("--bay", required=True)
    ap.add_argument("--status", required=True); ap.add_argument("--floor")
    ap.add_argument("--occupied-values", default="occupied,1,true,1.0")
    a = ap.parse_args()
    result = aggregate(a.source, a.timestamp, a.bay, a.status, a.floor, a.occupied_values.split(","))
    result.to_csv(a.output, index=False)
    print(f"wrote {len(result)} timestamp groups; floors: {sorted(result.floor.unique().tolist()) if a.floor else 'not supplied'}")


if __name__ == "__main__": main()
