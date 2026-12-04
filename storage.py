"""SQLite storage and CSV export for the traffic tracker."""

import csv
import sqlite3
from datetime import date, time
from random import Random

DESTINATIONS = ("Lidl", "Centra")
MOODS = ("Good", "Mid", "Bad")
CSV_FIELDS = ("id", "date", "time", "destination", "cars", "notes", "mood")
MAX_CARS = 2**63 - 1
SIMULATED_TAG = "[Simulated] "
NOTE_ESCAPE = "\\"

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    destination TEXT NOT NULL CHECK (destination IN ('Lidl', 'Centra')),
    cars INTEGER NOT NULL CHECK (typeof(cars) = 'integer' AND cars >= 0),
    notes TEXT NOT NULL DEFAULT '',
    mood TEXT NOT NULL DEFAULT ''
);
"""

SIMULATED_COUNTS = (
    ("2026-11-06", "09:10", "Lidl", 18),
    ("2026-11-06", "17:35", "Centra", 23),
    ("2026-11-07", "11:20", "Centra", 14),
    ("2026-11-08", "14:45", "Lidl", 24),
    ("2026-11-09", "08:15", "Centra", 12),
    ("2026-11-09", "16:40", "Lidl", 29),
    ("2026-11-10", "13:15", "Centra", 17),
    ("2026-11-11", "17:20", "Lidl", 33),
    ("2026-11-12", "08:45", "Lidl", 16),
    ("2026-11-12", "18:10", "Centra", 20),
    ("2026-11-13", "12:05", "Centra", 18),
    ("2026-11-13", "17:50", "Lidl", 32),
    ("2026-11-14", "10:30", "Lidl", 26),
    ("2026-11-15", "15:10", "Centra", 10),
    ("2026-11-16", "08:05", "Centra", 9),
    ("2026-11-16", "18:25", "Lidl", 21),
    ("2026-11-17", "13:50", "Lidl", 28),
    ("2026-11-18", "07:55", "Centra", 7),
    ("2026-11-18", "17:10", "Lidl", 34),
    ("2026-11-19", "12:15", "Lidl", 23),
    ("2026-11-20", "08:30", "Lidl", 19),
    ("2026-11-20", "16:55", "Centra", 24),
    ("2026-11-21", "11:45", "Centra", 20),
    ("2026-11-22", "14:30", "Lidl", 31),
    ("2026-11-23", "09:20", "Centra", 15),
    ("2026-11-23", "17:45", "Lidl", 30),
    ("2026-11-24", "13:05", "Centra", 16),
    ("2026-11-25", "08:50", "Lidl", 20),
    ("2026-11-25", "19:00", "Centra", 11),
    ("2026-11-26", "12:45", "Lidl", 25),
    ("2026-11-27", "12:10", "Centra", 18),
    ("2026-11-27", "18:15", "Lidl", 37),
    ("2026-11-28", "11:05", "Lidl", 34),
    ("2026-11-29", "16:25", "Centra", 12),
    ("2026-11-30", "08:40", "Centra", 13),
    ("2026-11-30", "17:30", "Lidl", 29),
    ("2026-12-01", "12:50", "Lidl", 27),
    ("2026-12-02", "09:35", "Lidl", 18),
    ("2026-12-02", "18:50", "Centra", 22),
    ("2026-12-03", "11:55", "Centra", 16),
    ("2026-12-03", "15:50", "Lidl", 24),
)


def _encode_notes(notes, simulated=False):
    if simulated:
        return SIMULATED_TAG + notes
    # Escape observed notes that would otherwise be read as a tag or an escape.
    if notes.startswith((SIMULATED_TAG, NOTE_ESCAPE)):
        return NOTE_ESCAPE + notes
    return notes


def _decode_notes(notes):
    if notes.startswith(SIMULATED_TAG):
        return notes[len(SIMULATED_TAG):], True
    if notes.startswith(NOTE_ESCAPE):
        return notes[len(NOTE_ESCAPE):], False
    return notes, False


def _has_table(db, name):
    return db.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?", (name,)
    ).fetchone() is not None


def _migrate_notes(db, has_source, has_metadata):
    if has_source:
        simulated_rows = db.execute("SELECT id FROM records WHERE source = 'Simulated'")
    elif has_metadata:
        simulated_rows = db.execute(
            """SELECT id FROM records WHERE EXISTS (
                   SELECT 1 FROM metadata WHERE key = 'simulated:' || records.id AND value = '1'
               )"""
        )
    else:
        simulated_rows = ()
    simulated_ids = {row["id"] for row in simulated_rows}

    updates = []
    for row in db.execute("SELECT id, notes FROM records"):
        stored_notes = _encode_notes(row["notes"], row["id"] in simulated_ids)
        if stored_notes != row["notes"]:
            updates.append((stored_notes, row["id"]))
    db.executemany("UPDATE records SET notes = ? WHERE id = ?", updates)


def _upgrade_database(db, schema_version, had_records, had_metadata):
    if had_records:
        columns = {column["name"] for column in db.execute("PRAGMA table_info(records)")}
        has_source = "source" in columns
        if schema_version == 0 or has_source or had_metadata:
            # Move simulated labels into Notes before removing their old storage.
            _migrate_notes(db, has_source, had_metadata)
        if has_source:
            db.execute("ALTER TABLE records DROP COLUMN source")
        if "mood" not in columns:
            db.execute("ALTER TABLE records ADD COLUMN mood TEXT NOT NULL DEFAULT ''")
    if had_metadata:
        db.execute("DROP TABLE metadata")


def _insert_starter_records(db):
    moods = Random(42).choices(MOODS, weights=(5, 3, 2), k=len(SIMULATED_COUNTS))
    db.executemany(
        """INSERT INTO records (date, time, destination, cars, notes, mood)
           VALUES (?, ?, ?, ?, ?, ?)""",
        ((*row, SIMULATED_TAG, mood) for row, mood in zip(SIMULATED_COUNTS, moods)),
    )


def open_database(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            # Setting up the database is one transaction, including any sample records.
            db.execute("BEGIN IMMEDIATE")
            schema_version = db.execute("PRAGMA user_version").fetchone()[0]
            had_records = _has_table(db, "records")
            had_metadata = _has_table(db, "metadata")

            # Check table existence before CREATE so empty existing databases stay empty.
            is_new = schema_version == 0 and not had_records and not had_metadata
            db.execute(SCHEMA)
            _upgrade_database(db, schema_version, had_records, had_metadata)
            if is_new:
                _insert_starter_records(db)
            if schema_version == 0:
                db.execute("PRAGMA user_version = 1")
    except sqlite3.Error:
        db.close()
        raise
    return db


def validate_record(date_text, time_text, destination, cars_text, notes, mood=""):
    try:
        if date.fromisoformat(date_text).isoformat() != date_text:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Enter a valid date in YYYY-MM-DD format.") from None

    try:
        if time.fromisoformat(time_text).strftime("%H:%M") != time_text:
            raise ValueError
    except (TypeError, ValueError):
        raise ValueError("Enter a valid 24-hour time in HH:MM format.") from None

    if destination not in DESTINATIONS:
        raise ValueError("Choose Lidl or Centra.")
    count_text = cars_text.strip() if isinstance(cars_text, str) else ""
    if not count_text.isascii() or not count_text.isdecimal():
        raise ValueError("Enter the car count as a whole number of 0 or more.")
    digits = count_text.lstrip("0") or "0"
    if len(digits) > 19 or int(digits) > MAX_CARS:
        raise ValueError(f"The car count cannot exceed {MAX_CARS:,}.")
    return date_text, time_text, destination, int(digits), notes.strip(), mood.strip()


def fetch_records(db):
    records = []
    for row in db.execute("SELECT * FROM records ORDER BY date DESC, time DESC, id DESC"):
        record = dict(row)
        record["notes"], record["simulated"] = _decode_notes(record["notes"])
        records.append(record)
    return records


def add_record(db, record):
    date_text, time_text, destination, cars, notes, mood = record
    with db:
        result = db.execute(
            """INSERT INTO records (date, time, destination, cars, notes, mood)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (date_text, time_text, destination, cars, _encode_notes(notes), mood),
        )
    return result.lastrowid


def edit_record(db, record_id, record):
    date_text, time_text, destination, cars, notes, mood = record
    with db:
        current = db.execute("SELECT notes FROM records WHERE id = ?", (record_id,)).fetchone()
        if current is None:
            raise ValueError("That record no longer exists.")
        _, simulated = _decode_notes(current["notes"])
        result = db.execute(
            """UPDATE records SET date = ?, time = ?, destination = ?, cars = ?, notes = ?, mood = ?
               WHERE id = ?""",
            (date_text, time_text, destination, cars, _encode_notes(notes, simulated), mood, record_id),
        )
        if result.rowcount == 0:
            raise ValueError("That record no longer exists.")


def delete_record(db, record_id):
    with db:
        result = db.execute("DELETE FROM records WHERE id = ?", (record_id,))
        if result.rowcount == 0:
            raise ValueError("That record no longer exists.")


def delete_all_records(db):
    with db:
        db.execute("DELETE FROM records")


def export_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            fields = {field: row[field] for field in CSV_FIELDS}
            if row["simulated"]:
                fields["notes"] = f"Simulated walk. {row['notes']}" if row["notes"] else "Simulated walk."
            writer.writerow(fields)
