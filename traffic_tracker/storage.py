"""CSV validation and transactional SQLite loading. CSV is the source of truth."""

import csv
import math
import os
import re
import sqlite3
import tempfile
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
FIELDS = (
    "date", "start_time", "location", "duration_minutes", "cars", "bikes",
    "buses", "pedestrians", "weather", "notes",
)
COUNTS = ("cars", "bikes", "buses", "pedestrians")
WEATHER = ("dry", "rain", "drizzle", "snow")


def today() -> str:
    """Use the collection location's calendar day, including daylight saving."""
    return datetime.now(ZoneInfo("Europe/Dublin")).date().isoformat()


def validate_observation(raw: dict) -> dict:
    """Normalise a row; missing numeric values are errors, never assumed zero."""
    row = {field: str(raw[field]).strip() if raw.get(field) is not None else "" for field in FIELDS}
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", row["date"]):
        raise ValueError("date must use YYYY-MM-DD")
    try:
        observed_date = date.fromisoformat(row["date"])
    except ValueError as exc:
        raise ValueError("date must be a real calendar date") from exc
    if observed_date > date.fromisoformat(today()):
        raise ValueError("date cannot be in the future")
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", row["start_time"]):
        raise ValueError("start_time must use 24-hour HH:MM")
    if not row["location"] or len(row["location"]) > 100:
        raise ValueError("location must contain 1–100 characters")
    try:
        duration = float(row["duration_minutes"])
    except ValueError as exc:
        raise ValueError("duration_minutes must be a number") from exc
    if not math.isfinite(duration) or not 1 <= duration <= 60:
        raise ValueError("duration_minutes must be between 1 and 60")
    row["duration_minutes"] = duration
    for column in COUNTS:
        if not re.fullmatch(r"\d+", row[column]) or len(row[column]) > 5:
            raise ValueError(f"{column} must be a whole number between 0 and 10000")
        row[column] = int(row[column])
        if row[column] > 10000:
            raise ValueError(f"{column} exceeds the 10000-per-window limit; check the count")
    row["weather"] = row["weather"].lower()
    if row["weather"] not in WEATHER:
        raise ValueError(f"weather must be one of: {', '.join(WEATHER)}")
    if len(row["notes"]) > 500:
        raise ValueError("notes must contain at most 500 characters")
    return row


def observation_key(row: dict) -> tuple:
    """One observation per start time and location; ignore location casing."""
    return row["date"], row["start_time"], row["location"].casefold()


def read_observations(path: Path) -> list[dict]:
    """Validate the entire CSV, reporting line numbers before any DB mutation."""
    rows, errors, seen = [], [], set()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        header = tuple(reader.fieldnames or ())
        if header not in (FIELDS, FIELDS[:-1]):
            raise ValueError("CSV header must be exactly: " + ",".join(FIELDS)
                             + " (the trailing notes column is optional)")
        for raw in reader:
            line = reader.line_num
            try:
                if None in raw or any(value is None for value in raw.values()):
                    raise ValueError("row has the wrong number of columns")
                row = validate_observation(raw)
                key = observation_key(row)
                if key in seen:
                    raise ValueError("duplicate date, start_time and location")
                seen.add(key)
                rows.append(row)
            except ValueError as exc:
                errors.append(f"CSV line {line}: {exc}")
    if errors:
        raise ValueError("CSV validation failed; database unchanged:\n" + "\n".join(errors))
    return rows


def initialise_csv(path: Path) -> None:
    """Create a header-only CSV if absent, leaving existing observations intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerow(FIELDS)
    except FileExistsError:
        pass


def add_observation(path: Path, raw: dict) -> None:
    """Validate and atomically replace CSV so an interrupted write cannot truncate it."""
    row = validate_observation(raw)
    existing = read_observations(path)
    if observation_key(row) in {observation_key(item) for item in existing}:
        raise ValueError("An observation already exists at that date, time and location")
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", newline="", encoding="utf-8", dir=path.parent, delete=False
        ) as handle:
            temporary_path = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows([*existing, row])
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def sync_database(csv_path: Path, db_path: Path) -> int:
    """Rebuild the observation snapshot atomically, reflecting CSV edits and deletions."""
    rows = read_observations(csv_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as connection, connection:
        connection.executescript((ROOT / "sql" / "schema.sql").read_text())
        # A failed insert rolls back the deletion as part of the same transaction.
        connection.execute("DELETE FROM observations")
        columns = ",".join(FIELDS)
        placeholders = ",".join("?" for _ in FIELDS)
        connection.executemany(
            f"INSERT INTO observations ({columns}) VALUES ({placeholders})",
            [tuple(row[field] for field in FIELDS) for row in rows],
        )
    return len(rows)
