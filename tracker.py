import sqlite3
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from tkinter import filedialog, messagebox

import pandas as pd

from storage import (
    DESTINATIONS,
    add_record,
    delete_all_records,
    delete_record,
    edit_record,
    export_csv,
    fetch_records,
    validate_record,
)


DATABASE = Path(__file__).with_name("car_counts.sqlite3")


def destination_averages(frame):
    averages = {}
    for destination, car_counts in frame.groupby("destination")["cars"]:
        total_cars = sum(int(count) for count in car_counts)
        # Keep the averages exact when deciding whether the routes tie.
        averages[destination] = Fraction(total_cars, len(car_counts))
    return pd.Series(averages, dtype=object).reindex(DESTINATIONS)


def summarize(records):
    columns = ["id", "date", "time", "destination", "cars", "notes"]
    frame = pd.DataFrame.from_records([dict(row) for row in records], columns=columns)
    car_counts = frame["cars"]
    total_cars = sum(int(count) for count in car_counts)
    averages = destination_averages(frame)
    available_averages = averages.dropna()
    busiest_destinations = available_averages[available_averages == available_averages.max()].index
    busiest = "Tie" if len(busiest_destinations) > 1 else next(iter(busiest_destinations), "—")
    has_records = not frame.empty

    stats = {
        "Total observations": str(len(frame)),
        "Total cars": f"{total_cars:,}",
        "Average per trip": f"{car_counts.mean():.1f}" if has_records else "—",
        "Average for Lidl": f"{float(averages['Lidl']):.1f}" if pd.notna(averages['Lidl']) else "—",
        "Average for Centra": f"{float(averages['Centra']):.1f}" if pd.notna(averages['Centra']) else "—",
        "Minimum": f"{car_counts.min():,}" if has_records else "—",
        "Maximum": f"{car_counts.max():,}" if has_records else "—",
        "Standard deviation": f"{(car_counts - car_counts.min()).std(ddof=0):.1f}" if has_records else "—",
        "Highest average": busiest,
    }
    return stats, frame


class WalkTracker:
    """Handle record actions and refresh the view."""

    def __init__(self, root, database, draw_charts):
        self.root = root
        self.database = database
        self.draw_charts = draw_charts
        self.records = {}

    def refresh(self, message=""):
        """Reload both tabs after a change to the database."""
        rows = fetch_records(self.database)
        self.records = {str(row["id"]): row for row in rows}
        self.table.delete(*self.table.get_children())
        columns = self.table["columns"]
        for record_id, row in self.records.items():
            self.table.insert("", "end", iid=record_id, values=tuple(row[name] for name in columns))
        self.clear_fields()
        self.delete_all_button.state(["!disabled"] if rows else ["disabled"])

        stats, frame = summarize(rows)
        for label, value in stats.items():
            self.statistics[label].set(f"{label}: {value}")
        self.draw_charts(self.figure, frame)
        self.canvas.draw_idle()

        simulated = sum(row["simulated"] for row in rows)
        count = f"{len(rows)} records ({simulated} simulated)" if rows else "No observations yet."
        self.status.set(f"{message}  {count}" if message else count)

    def selected_record(self):
        selection = self.table.selection()
        return self.records.get(selection[0]) if selection else None

    def select_record(self, event=None):
        record = self.selected_record()
        state = ["!disabled"] if record else ["disabled"]
        self.edit_button.state(state)
        self.delete_button.state(state)
        if record:
            for name, field in self.form.items():
                field.set(record[name])

    def clear_fields(self):
        now = datetime.now()
        self.table.selection_remove(*self.table.selection())
        self.form["date"].set(now.strftime("%Y-%m-%d"))
        self.form["time"].set(now.strftime("%H:%M"))
        self.form["destination"].set(DESTINATIONS[0])
        for name in ("cars", "notes", "mood"):
            self.form[name].set("")
        self.select_record()
        self.cars_entry.focus_set()

    def save_record(self, edit=False):
        selected = self.selected_record() if edit else None
        if edit and selected is None:
            return
        try:
            record = validate_record(
                date_text=self.form["date"].get(),
                time_text=self.form["time"].get(),
                destination=self.form["destination"].get(),
                cars_text=self.form["cars"].get(),
                notes=self.form["notes"].get(),
                mood=self.form["mood"].get(),
            )
            if edit:
                edit_record(self.database, selected["id"], record)
            else:
                add_record(self.database, record)
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Could not save record", str(error), parent=self.root)
            return
        self.refresh("Record updated." if edit else "Record added.")

    def delete_records(self, delete_all=False):
        record = self.selected_record()
        if not delete_all and record is None:
            return
        prompt = "Delete every saved record?" if delete_all else "Delete the selected record?"
        if not messagebox.askyesno("Confirm deletion", prompt, parent=self.root):
            return
        try:
            if delete_all:
                delete_all_records(self.database)
            else:
                delete_record(self.database, record["id"])
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Could not delete records", str(error), parent=self.root)
            return
        self.refresh("All records deleted." if delete_all else "Record deleted.")

    def export_records(self):
        filename = filedialog.asksaveasfilename(parent=self.root, title="Export observations",
                                                 initialfile="car_observations.csv", defaultextension=".csv",
                                                 filetypes=[("CSV files", "*.csv")])
        if not filename:
            return
        path = Path(filename)
        if path.suffix.lower() != ".csv":
            messagebox.showerror("Could not export records", "Choose a filename ending in .csv.", parent=self.root)
            return
        try:
            export_csv(path, fetch_records(self.database))
        except (OSError, sqlite3.Error) as error:
            messagebox.showerror("Could not export records", str(error), parent=self.root)
            return
        self.status.set(f"Exported to {path.name}.")
