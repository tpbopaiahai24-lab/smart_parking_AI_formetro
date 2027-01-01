"""Fill a running SmartPark API with clearly labelled demo data (for demonstrations only).

Usage:  python tools/seed_demo.py [http://127.0.0.1:8000]
"""
import json
import sys
import urllib.error
import urllib.request

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/") + "/api/v1/"


def post(path, body):
    request = urllib.request.Request(BASE + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def main():
    sites = [("DEMO Metro Station Park and Ride", "Demo address 1", [("G", "North", "A", "car", 16), ("G", "Two-wheeler", "M", "motorcycle", 12), ("1", "South", "B", "car", 12)]),
             ("DEMO Interchange Car Park", "Demo address 2", [("G", "Main", "C", "car", 14)])]
    for name, address, zones in sites:
        try:
            facility = post("facilities", {"name": name, "address": address, "description": "Demo data, not a real site"})
        except urllib.error.HTTPError as error:
            if error.code != 409:
                raise
            print(f"Skipped, already present: {name}")
            continue
        for floor, zone_name, prefix, vehicle, count in zones:
            zone = post("zones", {"facility_id": facility["id"], "name": zone_name, "floor": floor})
            for n in range(1, count + 1):
                status = "occupied" if n % 3 == 0 or n % 7 == 0 else "unknown" if n % 11 == 0 else "available"
                post("slots", {"zone_id": zone["id"], "slot_code": f"{prefix}-{n:02d}", "vehicle_type": vehicle, "status": status})
        print(f"Added: {name}")


if __name__ == "__main__":
    main()
