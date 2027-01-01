"""Turn occupancy data from almost any table into facility-level snapshots.

Understands CSV, TSV, semicolon or pipe separated text, Excel (.xlsx), JSON and JSON Lines, in three shapes:
  totals  one row per moment: time + occupied/free/percentage (+ total)
  bays    one row per bay reading: time + bay + status
  visits  one row per stay: entry time + exit time (+ bay)
"""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import csv
import io
import json
import re
from zoneinfo import ZoneInfo

UTC = timezone.utc
MAX_ROWS = 1_000_000
MAX_SNAPSHOTS = 300_000
STEP = timedelta(minutes=10)
NAMES = {
    "time": "timestamp datetime date_time recorded_at observed_at observation_time time_stamp time date lastupdated last_updated updated_at ts",
    "entry": "entry entry_time arrival arrival_time arrivaltime arrivedat check_in checkin in_time time_in start start_time started_at",
    "exit": "exit exit_time departure departure_time departuretime check_out checkout out_time time_out end end_time ended_at",
    "occupied": "occupied occupied_slots occupied_spaces occupied_bays used in_use parked cars vehicles vehicle_count occupied_count occupancy",
    "available": "available free vacant empty available_slots available_spaces available_bays free_slots free_spaces availability vacancies available_lots lots_available",
    "total": "total capacity total_slots total_spaces total_bays slots spaces size total_lots num_slots",
    "percent": "occupancy_percentage occupancy_percent occupancy_rate percentage percent occupied_percent occupancy_pct utilisation utilization",
    "bay": "bay bay_id bayid slot slot_id slot_code slotid space space_id spot spot_id stall kerbsideid kerbside_id marker_id sensor_id deviceid street_marker lot_code",
    "status": "status state occupancy_status status_description vehicle_present vehiclepresent is_occupied occupancy occupied parked value",
}
NAMES = {role: names.split() for role, names in NAMES.items()}
OCCUPIED = {"1", "1.0", "true", "yes", "y", "occupied", "busy", "present", "full", "taken", "parked", "used", "car"}
FREE = {"0", "0.0", "false", "no", "n", "free", "available", "vacant", "empty", "unoccupied", "absent", "open", "nocar"}


class ImportProblem(ValueError):
    """Message is safe to show to the person importing."""


def decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def read_table(data: bytes) -> tuple[str, list[str], list[list]]:
    """(format, header, rows). The content decides the format, not the filename."""
    if data[:4] == b"PK\x03\x04":
        from openpyxl import load_workbook
        try:
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception as exc:
            raise ImportProblem("This Excel file could not be opened. Save it as .xlsx and try again.") from exc
        best = []
        for sheet in book.worksheets:
            rows = []
            for row in sheet.iter_rows(values_only=True):
                if any(v is not None and v != "" for v in row):
                    rows.append(list(row))
                if len(rows) > MAX_ROWS:
                    raise ImportProblem("Too many rows. The limit is 1,000,000.")
            best = max(best, rows, key=len)
        return ("Excel", *split_header(best))
    if data[:4] == b"\xd0\xcf\x11\xe0":
        raise ImportProblem("Old .xls files are not supported. Open it in Excel and save it as .xlsx.")
    if b"\x00" in data[:1000] and data[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise ImportProblem("This is not a data file. For photos and videos use Video Analysis.")
    text = decode(data).strip()
    if not text:
        raise ImportProblem("The file is empty.")
    if text[0] in "[{":
        return ("JSON", *from_records(json_records(text)))
    sample = text[:20000]
    first = sample.splitlines()[0]
    delimiter = max(",;\t|", key=first.count)
    try:
        rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter) if any(c.strip() for c in r)]
    except csv.Error as exc:
        raise ImportProblem("The text could not be read as a table.") from exc
    if len(rows) > MAX_ROWS:
        raise ImportProblem("Too many rows. The limit is 1,000,000.")
    return ({",": "CSV", ";": "CSV (semicolon)", "\t": "TSV", "|": "pipe-separated"}[delimiter], *split_header(rows))


def split_header(rows):
    """Skip title lines above the real header: take the first row that is as wide as the table usually is."""
    if len(rows) < 2:
        raise ImportProblem("The file needs a header row and at least one row of data.")
    def filled(row):
        return sum(v is not None and str(v).strip() != "" for v in row)
    usual = Counter(filled(r) for r in rows[:200]).most_common(1)[0][0]
    start = next((i for i, r in enumerate(rows[:20]) if filled(r) >= usual), 0)
    header = [str(v).strip() if v is not None else "" for v in rows[start]]
    return [h or f"column {i + 1}" for i, h in enumerate(header)], rows[start + 1:]


def json_records(text):
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        try:
            value = [json.loads(line) for line in text.splitlines() if line.strip()]
        except json.JSONDecodeError as exc:
            raise ImportProblem("The JSON could not be read.") from exc
    if isinstance(value, dict):
        if value.get("type") == "FeatureCollection":
            value = [f.get("properties") or {} for f in value.get("features", [])]
        else:
            lists = [v for v in value.values() if isinstance(v, list) and v and isinstance(v[0], dict)]
            value = max(lists, key=len) if lists else [value]
    if not isinstance(value, list) or not value or not all(isinstance(v, dict) for v in value):
        raise ImportProblem("The JSON should be a list of records.")
    return value


def from_records(records):
    header = list(dict.fromkeys(k for r in records for k in r))
    return [str(h) for h in header], [[r.get(h) for h in header] for r in records]


def slug(name):
    name = re.sub(r"([a-z])([A-Z])", r"\1_\2", str(name))
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(str(value).strip().rstrip("%").replace(",", ""))
    except ValueError:
        return None
    return result if result == result and abs(result) < 1e12 else None


def column_values(rows, index, limit=400):
    step = max(1, len(rows) // limit)
    return [r[index] for r in rows[::step] if index < len(r) and r[index] not in (None, "")]


def guess_columns(header, rows):
    """Best column for each role, from its name and then checked against its values."""
    slugs = [slug(h) for h in header]
    squashed = [s.replace("_", "") for s in slugs]
    found = {}
    def fits(role, i):
        values = column_values(rows, i)
        if not values:
            return False
        if role in ("time", "entry", "exit"):
            return sum(loose_time(v) for v in values) >= .8 * len(values)
        if role in ("occupied", "available") and share_column(header[i], values):
            return False
        if role in ("occupied", "available", "total", "percent"):
            return sum(number(v) is not None for v in values) >= .8 * len(values)
        if role == "status":
            return sum(str(v).strip().lower() in OCCUPIED | FREE for v in values) >= .8 * len(values)
        return True
    for role, names in NAMES.items():
        for name in names:
            i = next((i for i, s in enumerate(slugs) if (s == name or squashed[i] == name.replace("_", "")) and fits(role, i)), None)
            if i is not None:
                found[role] = header[i]
                break
    if "percent" not in found:
        i = next((i for i in range(len(header)) if share_column(header[i], column_values(rows, i))
                  and re.search("occup|util|full", header[i].lower()) and fits("percent", i)), None)
        if i is not None:
            found["percent"] = header[i]
    if "time" not in found and "entry" not in found:
        i = next((i for i in range(len(header)) if fits("time", i) and number(column_values(rows, i)[0]) is None), None)
        if i is not None:
            found["time"] = header[i]
    return found


def share_column(name, values):
    """A percentage or a 0-1 fraction rather than a count."""
    if re.search(r"%|percent|pct|\brate\b|_rate|ratio", name.lower()) or any(str(v).strip().endswith("%") for v in values[:50]):
        return True
    numbers = [n for n in map(number, values) if n is not None]
    return bool(numbers) and max(numbers) <= 1 and any(0 < n < 1 for n in numbers)


def loose_time(value):
    if isinstance(value, (datetime, date)):
        return True
    text = str(value).strip()
    return bool(re.match(r"^\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}|^\d{8}([T _]?\d{4,6})?$|^\d{10}(\.\d+)?$|^\d{13}$|^\d{1,2}[ -][A-Za-z]{3}|^[A-Za-z]{3,9}[ -]\d{1,2}[ ,-]+\d{4}", text))


class TimeReader:
    """Parse one column of times. Day/month order is worked out from the whole column, never row by row."""
    COMPACT = re.compile(r"^(\d{4})(\d{2})(\d{2})(?:[T _]?(\d{2})(\d{2})(\d{2})?)?$")
    ISO = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T _,]+(.+))?$")
    LOCAL = re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?:[T _,]+(.+))?$")
    DAY_NAME = re.compile(r"^(\d{1,2})[ -]([A-Za-z]{3})[a-z]*[ ,-]+(\d{4})(?:[T _,]+(.+))?$")
    NAME_DAY = re.compile(r"^([A-Za-z]{3})[a-z]*[ -](\d{1,2})[ ,-]+(\d{4})(?:[T _,]+(.+))?$")
    CLOCK = re.compile(r"^(\d{1,2})(?:[:.](\d{2})(?:[:.](\d{2})(?:[.,]\d+)?)?)?\s*([AaPp]\.?[Mm]\.?)?\s*(Z|[+-]\d{2}:?\d{2})?$")
    SHORT_CLOCK = re.compile(r"^(\d{2})(\d{2})(\d{2})?$")
    MONTHS = {m: i + 1 for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}

    def __init__(self, values, zone, day_first=None):
        self.zone, self.cache, self.ambiguous = zone, {}, False
        firsts = seconds = 0
        for v in values:
            if isinstance(v, str) and (match := re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.]\d{2,4}", v)):
                firsts, seconds = max(firsts, int(match[1])), max(seconds, int(match[2]))
        if firsts > 12 or seconds > 12:
            self.day_first = firsts > 12
        else:
            self.ambiguous = bool(firsts)
            self.day_first = True if day_first is None else day_first

    def __call__(self, value):
        if value is None or value == "":
            return None
        key = value if isinstance(value, (str, int, float, datetime, date)) else str(value)
        if key not in self.cache:
            if len(self.cache) > 200_000:
                self.cache.clear()
            self.cache[key] = self._parse(value)
        return self.cache[key]

    def _parse(self, value):
        if isinstance(value, datetime):
            return self._utc(value)
        if isinstance(value, date):
            return self._utc(datetime(value.year, value.month, value.day))
        text = str(value).strip()
        if re.fullmatch(r"\d{10}(\.\d+)?|\d{13}", text):
            return datetime.fromtimestamp(float(text) / (1000 if len(text) == 13 else 1), UTC)
        try:
            if match := self.COMPACT.match(text):
                return self._utc(datetime(*(int(v or 0) for v in match.groups())))
            if match := self.ISO.match(text):
                year, month, day, rest = match.groups()
            elif match := self.LOCAL.match(text):
                first, second, year, rest = match.groups()
                day, month = (first, second) if self.day_first else (second, first)
                year = int(year) + 2000 if len(year) == 2 else year
            elif match := self.DAY_NAME.match(text):
                day, name, year, rest = match.groups()
                month = self.MONTHS[name.lower()]
            elif match := self.NAME_DAY.match(text):
                name, day, year, rest = match.groups()
                month = self.MONTHS[name.lower()]
            else:
                return None
            moment = datetime(int(year), int(month), int(day))
            return self._utc(self._clock(moment, rest.strip()) if rest else moment)
        except (ValueError, KeyError, OverflowError):
            return None

    def _clock(self, day, text):
        if match := self.SHORT_CLOCK.match(text):
            return day.replace(hour=int(match[1]), minute=int(match[2]), second=int(match[3] or 0))
        match = self.CLOCK.match(text)
        if not match:
            raise ValueError("unreadable clock time")
        hour = int(match[1])
        if match[4]:
            if not 1 <= hour <= 12:
                raise ValueError("unreadable clock time")
            hour = hour % 12 + (12 if match[4][0] in "Pp" else 0)
        day = day.replace(hour=hour, minute=int(match[2] or 0), second=int(match[3] or 0))
        if match[5]:
            sign, digits = (1, "0000") if match[5] == "Z" else (-1 if match[5][0] == "-" else 1, match[5][1:].replace(":", ""))
            day = day.replace(tzinfo=timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:]))))
        return day

    def _utc(self, value):
        value = value if value.tzinfo else value.replace(tzinfo=self.zone)
        return value.astimezone(UTC)


def convert(header, rows, columns, zone_name="UTC", capacity=None, day_first=None):
    """Returns (shape, snapshots, skipped reasons, notes). A snapshot is (time, available, occupied, uncertain)."""
    try:
        zone = ZoneInfo(zone_name)
    except Exception as exc:
        raise ImportProblem("Unknown time zone.") from exc
    unknown = [c for c in columns.values() if c not in header]
    if unknown:
        raise ImportProblem(f"Column not found: {unknown[0]}")
    at = {role: header.index(name) for role, name in columns.items()}
    def get(row, role):
        i = at.get(role)
        return row[i] if i is not None and i < len(row) else None
    skipped, notes = Counter(), []
    def reader(role):
        result = TimeReader((get(r, role) for r in rows), zone, day_first)
        if result.ambiguous:
            notes.append(f"Dates like 03/04 could mean two things. They were read as {'day/month' if result.day_first else 'month/day'}.")
        return result
    if "entry" in at and "exit" in at:
        shape, result = "visits", from_visits(rows, get, reader("entry"), reader("exit"), capacity, skipped, notes)
    elif "time" not in at:
        raise ImportProblem("No date and time column was recognised. Choose it below.")
    elif "occupied" in at and not ("bay" in at and "status" in at) or "available" in at or "percent" in at:
        shape, result = "totals", from_totals(rows, get, reader("time"), at, capacity, skipped, notes)
    elif "bay" in at and "status" in at:
        shape, result = "bays", from_bays(rows, get, reader("time"), skipped, notes)
    else:
        raise ImportProblem("Nothing to count was found. Choose an occupied, free, percentage or status column.")
    limit = datetime.now(UTC)
    future = sum(1 for s in result if s[0] > limit)
    if future:
        skipped["time in the future"] += future
        result = [s for s in result if s[0] <= limit]
    if len(result) > MAX_SNAPSHOTS:
        raise ImportProblem("This covers too much time for one import. Split the file.")
    return shape, sorted(result), skipped, notes


def from_totals(rows, get, when, at, capacity, skipped, notes):
    if "total" not in at and not capacity and not {"occupied", "available"} <= at.keys():
        raise ImportProblem("Enter the total number of bays, because the file does not contain it.")
    result = {}
    shares = [n for n in (number(get(r, "percent")) for r in rows) if n is not None] if "percent" in at else []
    scale = 1 if shares and max(shares) <= 1 and any(0 < n < 1 for n in shares) else 100
    for row in rows:
        moment = when(get(row, "time"))
        if moment is None:
            skipped["unreadable time"] += 1
            continue
        occupied, free, percent = number(get(row, "occupied")), number(get(row, "available")), number(get(row, "percent"))
        total = number(get(row, "total")) or capacity
        if total is None and occupied is not None and free is not None:
            total = occupied + free
        if occupied is None and free is not None and total is not None:
            occupied = total - free
        if occupied is None and percent is not None and total is not None:
            occupied = total * percent / scale
        if occupied is None or total is None:
            skipped["missing numbers"] += 1
        elif total <= 0 or not 0 <= occupied <= total:
            skipped["occupied is negative or above the total"] += 1
        else:
            moment = moment.replace(second=0, microsecond=0)
            if moment in result:
                skipped["same minute repeated (last one kept)"] += 1
            result[moment] = (round(total) - round(occupied), round(occupied), 0)
    if "percent" in at and not {"occupied", "available"} & at.keys():
        notes.append("Counts were worked out from percentages, so they are rounded.")
    return [(k, *v) for k, v in result.items()]


def floor_step(moment):
    return moment - timedelta(minutes=moment.minute % 10, seconds=moment.second, microseconds=moment.microsecond)


def from_bays(rows, get, when, skipped, notes):
    groups, bays = {}, set()
    for row in rows:
        moment, bay, status = when(get(row, "time")), get(row, "bay"), str(get(row, "status")).strip().lower()
        if moment is None:
            skipped["unreadable time"] += 1
        elif bay in (None, ""):
            skipped["missing bay"] += 1
        elif status not in OCCUPIED and status not in FREE:
            skipped["unknown status"] += 1
        else:
            bay = str(bay).strip()
            bays.add(bay)
            slot = groups.setdefault(floor_step(moment), {})
            if bay not in slot or slot[bay][0] <= moment:
                slot[bay] = (moment, status in OCCUPIED)
    # Sensors often report changes only. Carry each bay's last state forward for up to 24 hours.
    result, known = [], {}
    for moment in sorted(groups):
        known.update({bay: (moment, state) for bay, (_, state) in groups[moment].items()})
        fresh = [state for seen, state in known.values() if moment - seen <= timedelta(hours=24)]
        result.append((moment, len(fresh) - sum(fresh), sum(fresh), len(bays) - len(fresh)))
    notes.append(f"{len(bays)} bays found. Readings are grouped into 10-minute steps.")
    return result


def from_visits(rows, get, enter, leave, capacity, skipped, notes):
    if not capacity:
        raise ImportProblem("Enter the total number of bays. Entry and exit times alone do not say how many there are.")
    changes, last = Counter(), None
    for row in rows:
        start, raw_end = enter(get(row, "entry")), get(row, "exit")
        end = leave(raw_end)
        if start is None or (end is None and raw_end not in (None, "")):
            skipped["unreadable time"] += 1
        elif end is not None and end < start:
            skipped["exit before entry"] += 1
        elif end is not None and end - start > timedelta(days=60):
            skipped["stay longer than 60 days"] += 1
        else:
            changes[start] += 1
            if end:
                changes[end] -= 1
            last = max(last or start, end or start)
    if not changes:
        return []
    moments, i, inside, over = sorted(changes), 0, 0, 0
    step, result = floor_step(moments[0]), []
    if (last - step) / STEP > MAX_SNAPSHOTS:
        raise ImportProblem("This covers too much time for one import. Split the file.")
    while step <= last:
        while i < len(moments) and moments[i] <= step:
            inside += changes[moments[i]]
            i += 1
        over += inside > capacity
        occupied = min(inside, capacity)
        result.append((step, capacity - occupied, occupied, 0))
        step += STEP
    if over:
        notes.append(f"More vehicles than bays at {over} moments. Those are shown as full; check the total number of bays.")
    return result
