"""SQLite storage and CSV export for the traffic tracker."""

import csv
import sqlite3
from datetime import date, time
from random import Random

DESTINATIONS = ("Lidl", "Centra")
MOODS = ("Good", "Mid", "Bad")
CSV_FIELDS = ("id", "date", "time", "destination", "cars", "notes", "mood")
MAX_CARS = 2**63 - 1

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
CREATE TABLE IF NOT EXISTS metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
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


def open_database(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            columns = {column["name"] for column in db.execute("PRAGMA table_info(records)")}
            legacy = "source" in columns
            if legacy:
                db.execute("DELETE FROM metadata WHERE key GLOB 'simulated:*'")
                db.execute(
                    """INSERT INTO metadata (key, value)
                       SELECT 'simulated:' || id, '1' FROM records WHERE source = 'Simulated'"""
                )
                db.execute("ALTER TABLE records DROP COLUMN source")
            if "mood" not in columns:
                db.execute("ALTER TABLE records ADD COLUMN mood TEXT NOT NULL DEFAULT ''")

            marker = db.execute("INSERT OR IGNORE INTO metadata VALUES ('starter_records', '1')")
            if marker.rowcount and not legacy:
                for record in SIMULATED_COUNTS:
                    result = db.execute(
                        "INSERT INTO records (date, time, destination, cars) VALUES (?, ?, ?, ?)",
                        record,
                    )
                    db.execute("INSERT INTO metadata VALUES (?, '1')", (f"simulated:{result.lastrowid}",))

            mood_marker = db.execute("INSERT OR IGNORE INTO metadata VALUES ('starter_moods', '1')")
            if mood_marker.rowcount:
                blank_rows = db.execute(
                    """SELECT id FROM records WHERE mood = '' AND EXISTS (
                           SELECT 1 FROM metadata WHERE key = 'simulated:' || records.id AND value = '1'
                       ) ORDER BY id"""
                ).fetchall()
                moods = Random(42).choices(MOODS, weights=(5, 3, 2), k=len(blank_rows))
                db.executemany(
                    "UPDATE records SET mood = ? WHERE id = ?",
                    ((mood, row["id"]) for mood, row in zip(moods, blank_rows)),
                )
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
    return db.execute(
        """SELECT records.*, EXISTS (
               SELECT 1 FROM metadata WHERE key = 'simulated:' || records.id AND value = '1'
           ) AS simulated
           FROM records ORDER BY date DESC, time DESC, id DESC"""
    ).fetchall()


def add_record(db, record):
    with db:
        result = db.execute(
            """INSERT INTO records (date, time, destination, cars, notes, mood)
               VALUES (?, ?, ?, ?, ?, ?)""",
            record,
        )
    return result.lastrowid


def edit_record(db, record_id, record):
    with db:
        result = db.execute(
            """UPDATE records SET date = ?, time = ?, destination = ?, cars = ?, notes = ?, mood = ?
               WHERE id = ?""",
            (*record, record_id),
        )
        if result.rowcount == 0:
            raise ValueError("That record no longer exists.")


def delete_record(db, record_id):
    with db:
        result = db.execute("DELETE FROM records WHERE id = ?", (record_id,))
        if result.rowcount == 0:
            raise ValueError("That record no longer exists.")
        db.execute("DELETE FROM metadata WHERE key = 'simulated:' || CAST(? AS INTEGER)", (record_id,))


def delete_all_records(db):
    with db:
        db.execute("DELETE FROM records")
        db.execute("DELETE FROM metadata WHERE key GLOB 'simulated:*'")


def export_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            fields = {field: row[field] for field in CSV_FIELDS}
            if row["simulated"]:
                fields["notes"] = f"Simulated walk. {row['notes']}" if row["notes"] else "Simulated walk."
            writer.writerow(fields)
