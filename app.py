import sqlite3
import tkinter as tk
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from storage import (
    DESTINATIONS,
    MOODS,
    add_record,
    delete_all_records,
    delete_record,
    edit_record,
    export_csv,
    fetch_records,
    open_database,
    validate_record,
)


DATABASE = Path(__file__).with_name("car_counts.sqlite3")
COLUMNS = {
    "date": ("Date", 105),
    "time": ("Time", 70),
    "destination": ("Destination", 110),
    "cars": ("Cars", 70),
    "notes": ("Notes", 280),
    "mood": ("Mood", 120),
}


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


def draw_charts(figure, frame):
    figure.clear()
    destinations, timeline, distribution = figure.subplots(1, 3)
    destinations.set(title="Average by destination", ylabel="Cars per trip")
    timeline.set(title="Cars over time", ylabel="Cars")
    distribution.set(title="Distribution of car counts", xlabel="Cars per trip", ylabel="Trips")

    if frame.empty:
        for axis in (destinations, timeline, distribution):
            axis.text(0.5, 0.5, "No records", transform=axis.transAxes, ha="center", va="center")
            axis.set_xticks([])
            axis.set_yticks([])
        return

    means = destination_averages(frame)
    destinations.set_xticks(range(len(DESTINATIONS)), DESTINATIONS)
    destinations.set_xlim(-0.5, len(DESTINATIONS) - 0.5)
    for position, mean in enumerate(means):
        if pd.notna(mean):
            destinations.bar(position, float(mean), width=0.6)
        else:
            destinations.text(position, 0.05, "No records", transform=destinations.get_xaxis_transform(),
                              ha="center", fontsize=8)
    destinations.set_ylim(bottom=0)

    walks_by_time = frame.sort_values(["date", "time", "id"])
    timestamps = [
        datetime.fromisoformat(f"{day}T{time}")
        for day, time in zip(walks_by_time["date"], walks_by_time["time"])
    ]
    timeline.plot(timestamps, walks_by_time["cars"], marker="o", markersize=3)
    first_walk, last_walk = timestamps[0], timestamps[-1]
    middle_of_period = first_walk + (last_walk - first_walk) / 2
    ticks = [first_walk] if first_walk == last_walk else [first_walk, middle_of_period, last_walk]
    tick_labels = [timestamp.strftime("%d %b %Y\n%H:%M") for timestamp in ticks]
    timeline.set_xticks(ticks, tick_labels, fontsize=8)
    timeline.yaxis.set_major_locator(MaxNLocator(integer=True))

    car_counts = frame["cars"]
    minimum = int(car_counts.min())
    count_range = int(car_counts.max()) - minimum
    bins = [value - 0.5 for value in range(count_range + 2)] if count_range < 10 else 10
    # Plot offsets so nearby large counts stay distinct.
    count_offsets = (car_counts - minimum).astype(float)
    distribution.hist(count_offsets, bins=bins, edgecolor="white")
    distribution.xaxis.set_major_locator(MaxNLocator(integer=True))
    distribution.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{minimum + int(value):,}"))
    distribution.yaxis.set_major_locator(MaxNLocator(integer=True))


class WalkTracker:
    """Manage the walk form, records table and statistics view."""

    def __init__(self, root, database):
        self.root = root
        self.database = database
        self.form = {name: tk.StringVar() for name in COLUMNS}
        self.status = tk.StringVar()
        self.records = {}

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        records_tab = ttk.Frame(tabs, padding=12)
        stats_tab = ttk.Frame(tabs, padding=12)
        tabs.add(records_tab, text="Records")
        tabs.add(stats_tab, text="Statistics")
        self.build_records_tab(records_tab)
        self.build_statistics_tab(stats_tab)
        ttk.Label(root, textvariable=self.status).pack(anchor="w", padx=24, pady=8)
        self.refresh()

    def build_records_tab(self, tab):
        self.build_form(tab)
        self.build_record_buttons(tab)
        self.build_table(tab)

    def build_form(self, tab):
        form_frame = ttk.Frame(tab)
        form_frame.pack(fill="x", pady=(0, 10))
        fields = (
            ("date", "Date (YYYY-MM-DD)", 15),
            ("time", "Time (HH:MM)", 10),
            ("destination", "Destination", 13),
            ("cars", "Cars observed", 13),
            ("mood", "Mood (optional)", 15),
        )
        for column, (name, label, width) in enumerate(fields):
            ttk.Label(form_frame, text=label).grid(row=0, column=column, sticky="w", padx=(0, 16))
            if name == "destination":
                field = ttk.Combobox(form_frame, textvariable=self.form[name], values=DESTINATIONS,
                                     width=width, state="readonly")
            elif name == "mood":
                field = ttk.Combobox(form_frame, textvariable=self.form[name], values=MOODS, width=width)
            else:
                field = ttk.Entry(form_frame, textvariable=self.form[name], width=width)
            field.grid(row=1, column=column, sticky="w", padx=(0, 16), pady=(3, 0))
            if name == "cars":
                self.cars_entry = field
        ttk.Label(form_frame, text="Notes (optional)").grid(row=2, column=0, sticky="w", pady=(9, 3))
        ttk.Entry(form_frame, textvariable=self.form["notes"]).grid(row=3, column=0, columnspan=len(fields), sticky="ew")

    def build_record_buttons(self, tab):
        button_row = ttk.Frame(tab)
        button_row.pack(fill="x", pady=(0, 10))

        self.add_button = ttk.Button(button_row, text="Add Record", command=self.save_record)
        self.add_button.grid(row=0, column=0, padx=(0, 6))

        self.edit_button = ttk.Button(button_row, text="Edit Record", command=lambda: self.save_record(edit=True))
        self.edit_button.grid(row=0, column=1, padx=(0, 6))

        self.delete_button = ttk.Button(button_row, text="Delete Record", command=self.delete_records)
        self.delete_button.grid(row=0, column=2, padx=(0, 6))

        self.delete_all_button = ttk.Button(
            button_row, text="Delete All Records", command=lambda: self.delete_records(delete_all=True)
        )
        self.delete_all_button.grid(row=0, column=3, padx=(0, 6))

        self.clear_button = ttk.Button(button_row, text="Clear Fields", command=self.clear_fields)
        self.clear_button.grid(row=0, column=4, padx=(0, 6))

        self.export_button = ttk.Button(button_row, text="Export CSV", command=self.export_records)
        self.export_button.grid(row=0, column=5, padx=(0, 6))

    def build_table(self, tab):
        table_frame = ttk.Frame(tab)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_frame, columns=tuple(COLUMNS), show="headings", selectmode="browse")
        for name, (label, width) in COLUMNS.items():
            self.table.heading(name, text=label)
            self.table.column(name, width=width, minwidth=60, stretch=name == "notes",
                              anchor="e" if name == "cars" else "w")
        self.table.bind("<<TreeviewSelect>>", self.select_record)
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)

    def build_statistics_tab(self, tab):
        statistics = ttk.Frame(tab)
        statistics.pack(fill="x", pady=(0, 8))
        self.statistics = {}
        initial_stats, _ = summarize([])
        for position, label in enumerate(initial_stats):
            row, column = divmod(position, 3)
            statistics.columnconfigure(column, weight=1)
            value = tk.StringVar()
            self.statistics[label] = value
            ttk.Label(statistics, textvariable=value).grid(row=row, column=column, padx=(0, 12), pady=4, sticky="w")

        self.figure = Figure(figsize=(9, 4), layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, master=tab)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def refresh(self, message=""):
        """Reload both tabs after a change to the database."""
        rows = fetch_records(self.database)
        self.records = {str(row["id"]): row for row in rows}
        self.table.delete(*self.table.get_children())
        for record_id, row in self.records.items():
            self.table.insert("", "end", iid=record_id, values=tuple(row[name] for name in COLUMNS))
        self.clear_fields()
        self.delete_all_button.state(["!disabled"] if rows else ["disabled"])

        stats, frame = summarize(rows)
        for label, value in stats.items():
            self.statistics[label].set(f"{label}: {value}")
        draw_charts(self.figure, frame)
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


def main():
    root = tk.Tk()
    root.title("Lidl and Centra Walks")
    root.geometry("980x650")
    root.minsize(870, 540)
    try:
        database = open_database(DATABASE)
    except sqlite3.Error as error:
        messagebox.showerror("Could not open database", str(error), parent=root)
        root.destroy()
        return
    try:
        WalkTracker(root, database)
        root.mainloop()
    finally:
        database.close()


if __name__ == "__main__":
    main()
