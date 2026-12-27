"""Save a read-only comparison of production and diagnostic-only settings."""
import argparse
import json
from app.services.parking_diagnostics import run_diagnostics


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--video", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--interval", type=float, default=1)
    p.add_argument("--max-frames", type=int, default=12)
    p.add_argument("--probe-confidence", type=float, default=.1)
    p.add_argument("--probe-size", type=int, default=1280)
    args = p.parse_args()
    report = run_diagnostics(args.video, args.output, args.interval, args.max_frames,
                             args.probe_confidence, args.probe_size)
    print(json.dumps({"sampled_frames": report["sampled_frames"], "totals": report["totals"],
                      "probe_confidence_bins": report["probe_confidence_bins"]}, indent=2))


if __name__ == "__main__":
    main()
