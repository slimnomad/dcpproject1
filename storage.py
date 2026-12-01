"""SQLite storage and CSV export for the traffic tracker."""

import csv
import sqlite3
from contextlib import closing
from pathlib import Path

STARTER_DATABASE = Path(__file__).with_name("starter.sqlite3")
DESTINATIONS = ("Lidl", "Centra")
MOODS = ("Good", "Mid", "Bad")
CSV_FIELDS = ("id", "date", "time", "destination", "cars", "notes", "mood")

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

def _insert_starter_records(db):
    starter_uri = STARTER_DATABASE.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(starter_uri, uri=True)) as starter:
        walks = starter.execute(
            "SELECT date, time, destination, cars, notes, mood FROM records ORDER BY id"
        )
        db.executemany(
            """INSERT INTO records (date, time, destination, cars, notes, mood)
               VALUES (?, ?, ?, ?, ?, ?)""",
            walks,
        )


def open_database(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            records_table = db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'records'"
            ).fetchone()
            db.execute(SCHEMA)
            # A table with no walks can be an existing log that was cleared.
            if records_table is None:
                _insert_starter_records(db)
    except sqlite3.Error:
        db.close()
        raise
    return db


def fetch_records(db):
    rows = db.execute(
        """SELECT id, date, time, destination, cars, notes, mood
           FROM records ORDER BY date DESC, time DESC, id DESC"""
    )
    return [dict(row) for row in rows]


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


def delete_all_records(db):
    with db:
        db.execute("DELETE FROM records")


def export_csv(path, rows):
    with open(path, "w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(CSV_FIELDS)
        writer.writerows([row[field] for field in CSV_FIELDS] for row in rows)
