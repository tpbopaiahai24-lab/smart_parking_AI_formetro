"""Importing occupancy tables in different formats and shapes."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import io
import json
import pytest
from app.db.models import Facility, ParkingSlot, ParkingZone
from app.services import data_import as service
from app.services.occupancy_forecast import Forecaster

UTC = timezone.utc


def parse(data, **options):
    kind, header, rows = service.read_table(data if isinstance(data, bytes) else data.encode())
    return kind, *service.convert(header, rows, service.guess_columns(header, rows), **options)


@pytest.mark.parametrize("text,kind", [
    ("timestamp,occupied,total\n2026-01-05 10:00,30,40\n2026-01-05 10:10,35,40\n", "CSV"),
    ("Date Time;Free Spaces;Capacity\n05/01/2026 10:00;10;40\n25/01/2026 10:00;5;40\n", "CSV (semicolon)"),
    ("recorded_at\tOccupancy %\tcapacity\n2026-01-05T10:00:00Z\t75%\t40\n2026-01-05T10:10:00Z\t87.5%\t40\n", "TSV"),
    ("time,occupancy,capacity\n2026-01-05 10:00,0.75,40\n2026-01-05 10:10,0.875,40\n", "CSV"),
    (json.dumps({"data": [{"time": 1767607200, "occupied": 30, "available": 10}, {"time": 1767607800, "occupied": 35, "available": 5}]}), "JSON"),
    ('{"ts":"2026-01-05T10:00:00Z","occupied":30,"total":40}\n{"ts":"2026-01-05T10:10:00Z","occupied":35,"total":40}', "JSON"),
    ("City car park report\n\ntimestamp,occupied,total\n2026-01-05 10:00,30,40\n2026-01-05 10:10,35,40\n", "CSV")])
def test_totals_in_many_formats(text, kind):
    found, shape, snapshots, skipped, _ = parse(text)
    assert (found, shape, dict(skipped)) == (kind, "totals", {})
    assert [s[1:] for s in snapshots] == [(10, 30, 0), (5, 35, 0)]
    assert snapshots[0][0] == datetime(2026, 1, 5, 10, tzinfo=UTC)


def test_excel_and_utf16():
    from openpyxl import Workbook
    book = Workbook()
    book.active.append(["nothing here"])
    sheet = book.create_sheet("Data")
    sheet.append(["Date", "Occupied", "Total"])
    sheet.append([datetime(2026, 1, 5, 10), 3, 4])
    sheet.append([datetime(2026, 1, 5, 11), 4, 4])
    out = io.BytesIO()
    book.save(out)
    kind, shape, snapshots, *_ = parse(out.getvalue(), zone_name="Asia/Kolkata")
    assert kind == "Excel" and snapshots[0] == (datetime(2026, 1, 5, 4, 30, tzinfo=UTC), 1, 3, 0)
    assert parse("timestamp,occupied,total\n2026-01-05,1,2\n2026-01-06,1,2\n".encode("utf-16"))[1] == "totals"


def test_day_month_order_uses_the_whole_column():
    head = "date,occupied,total\n"
    assert parse(head + "03/04/2026 09:00 PM,1,2\n13/04/2026,1,2\n")[2][0][0] == datetime(2026, 4, 3, 21, tzinfo=UTC)
    assert parse(head + "03/04/2026,1,2\n04/13/2026,1,2\n")[2][0][0] == datetime(2026, 3, 4, tzinfo=UTC)
    *_, notes = parse(head + "03/04/2026,1,2\n04/05/2026,1,2\n")
    assert any("two things" in n for n in notes)


def test_bad_rows_are_counted_not_hidden():
    *_, snapshots, skipped, _ = parse("timestamp,occupied,total\n2026-01-05 10:00,3,4\nnonsense,3,4\n2026-01-05 10:20,9,4\n2026-01-05 10:30,,4\n"
                                      "2026-01-05 10:40,1,4\n2026-01-05 10:50,1,4\n2099-01-01 00:00,1,4\n")
    assert len(snapshots) == 3
    assert skipped == {"unreadable time": 1, "occupied is negative or above the total": 1, "missing numbers": 1, "time in the future": 1}


def test_bay_readings_carry_forward_and_visits_overlap():
    _, shape, snapshots, *_ = parse("slot_id,datetime,status\nA,2026-01-05 10:00,occupied\nB,2026-01-05 10:02,free\nB,2026-01-05 10:20,occupied\n")
    assert shape == "bays" and [s[1:] for s in snapshots] == [(1, 1, 0), (0, 2, 0)]
    text = "plate,entry_time,exit_time\nX,2026-01-05 10:00,2026-01-05 10:35\nY,2026-01-05 10:15,\nZ,2026-01-05 10:30,2026-01-05 10:00\n"
    _, shape, snapshots, skipped, _ = parse(text, capacity=5)
    assert shape == "visits" and [s[2] for s in snapshots] == [1, 1, 2, 2] and skipped["exit before entry"] == 1
    with pytest.raises(service.ImportProblem):
        parse(text)


@pytest.mark.parametrize("data", [b"", b"just one line", b"\x89PNG\r\n\x1a\n\x00\x00", b"\xd0\xcf\x11\xe0old", b"{broken"])
def test_unusable_files_give_a_clear_message(data):
    with pytest.raises(service.ImportProblem):
        parse(data)


def test_preview_then_import_reaches_analytics_and_forecast(client, db_session):
    facility = Facility(name="Imported", address="x")
    db_session.add(facility)
    db_session.flush()
    zone = ParkingZone(facility_id=facility.id, name="Z", floor="G")
    db_session.add(zone)
    db_session.flush()
    slot = ParkingSlot(zone_id=zone.id, slot_code="1", vehicle_type="car")
    db_session.add(slot)
    db_session.commit()
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    lines = ["timestamp,occupied,total"]
    for i in range(24 * 2 * 20):
        at = now - timedelta(minutes=30 * i)
        lines.append(f"{at.isoformat()},{80 if 8 <= at.hour < 18 else 20},100")
    body, url = "\n".join(lines).encode(), f"/api/v1/data-import?facility_id={facility.id}"
    preview = client.post(url, content=body).json()
    assert preview["snapshots"] == 960 and not preview["saved"]
    assert client.get(f"/api/v1/data-import/facilities/{facility.id}").json()["snapshots"] == 0
    for _ in range(2):                                     # importing twice must not double the data
        assert client.post(url + "&save=true", content=body).json()["saved"]
    assert client.get(f"/api/v1/data-import/facilities/{facility.id}").json()["snapshots"] == 960
    base = f"/api/v1/analytics/facilities/{facility.id}"
    assert client.get(base).json()["capacity"] == 100
    cells = client.get(base + "/heatmap", params={"timezone": "UTC"}).json()["cells"]
    assert cells[2][12] == 80 and cells[2][3] == 20
    forecast = client.get(f"/api/v1/predictions/facilities/{facility.id}").json()
    assert forecast["status"] == "ready" and forecast["predictions"][2]["method"] == "weekly_pattern"
    later = now + timedelta(minutes=120)
    assert forecast["predictions"][2]["percentage"] == pytest.approx(80 if 8 <= later.hour < 18 else 20, abs=3)
    # A bay changed on the map is added to the same history instead of hiding it.
    client.patch(f"/api/v1/slots/{slot.id}/status", json={"status": "occupied"})
    assert client.get(base).json()["observation_count"] >= 960
    assert client.post(url + "&mapping=%7B%22evil%22%3A%22x%22%7D", content=body).status_code == 422
    assert client.delete(f"/api/v1/data-import/facilities/{facility.id}").status_code == 204


def test_forecaster_picks_the_simple_method_for_flat_data():
    import numpy as np
    rng = np.random.default_rng(0)
    times, values = np.arange(0, 30 * 1440, 30.0), 50 + np.cumsum(rng.normal(0, .5, 1440))
    assert Forecaster(times, values).backtest(30)[0] == "persistence"
    method, errors = Forecaster(times, 50 + 40 * np.sin(times / 1440 * 2 * np.pi)).backtest(120)
    assert method == "weekly_pattern" and abs(errors["selected"]).mean() < 1 < abs(errors["persistence"]).mean()


@pytest.mark.parametrize("text,expected", [
    ("2015-11-25_11.02", "2015-11-25T11:02"), ("20150703_0805", "2015-07-03T08:05"), ("2015-11-25_1102", "2015-11-25T11:02"),
    ("2026/1/5 9:05", "2026-01-05T09:05"), ("2026-01-05 10:00 PM", "2026-01-05T22:00"), ("12/01/2026 12:10 am", "2026-01-12T00:10"),
    ("Jan 5, 2026 10:00", "2026-01-05T10:00"), ("05-Jan-2026 22:15", "2026-01-05T22:15"), ("2015-11-25T11:02:33.5+05:30", "2015-11-25T05:32:33"),
    ("1767607200000", "2026-01-05T10:00"), ("99/99/2026", None), ("2026-01-05 25:00", None), ("2026-01-05 banana", None), ("42", None)])
def test_time_formats_are_read_exactly_or_rejected(text, expected):
    found = service.TimeReader([], UTC)(text)
    assert found == (datetime.fromisoformat(expected).replace(tzinfo=UTC) if expected else None)
