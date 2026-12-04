import sqlite3
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, MaxNLocator

from storage import DESTINATIONS, MOODS, open_database
from tracker import DATABASE, WalkTracker, destination_averages, summarize


COLUMNS = {
    "date": ("Date", 105),
    "time": ("Time", 70),
    "destination": ("Destination", 110),
    "cars": ("Cars", 70),
    "notes": ("Notes", 280),
    "mood": ("Mood", 120),
}


def build_window(tracker):
    root = tracker.root
    tracker.form = {name: tk.StringVar() for name in COLUMNS}
    tracker.status = tk.StringVar()

    tabs = ttk.Notebook(root)
    tabs.pack(fill="both", expand=True, padx=12, pady=(12, 0))
    records_tab = ttk.Frame(tabs, padding=12)
    stats_tab = ttk.Frame(tabs, padding=12)
    tabs.add(records_tab, text="Records")
    tabs.add(stats_tab, text="Statistics")

    build_form(tracker, records_tab)
    build_buttons(tracker, records_tab)
    build_table(tracker, records_tab)
    build_statistics_tab(tracker, stats_tab)
    ttk.Label(root, textvariable=tracker.status).pack(anchor="w", padx=24, pady=8)


def build_form(tracker, tab):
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
            field = ttk.Combobox(
                form_frame, textvariable=tracker.form[name], values=DESTINATIONS, width=width, state="readonly"
            )
        elif name == "mood":
            field = ttk.Combobox(form_frame, textvariable=tracker.form[name], values=MOODS, width=width)
        else:
            field = ttk.Entry(form_frame, textvariable=tracker.form[name], width=width)
        field.grid(row=1, column=column, sticky="w", padx=(0, 16), pady=(3, 0))
        if name == "cars":
            tracker.cars_entry = field
    ttk.Label(form_frame, text="Notes (optional)").grid(row=2, column=0, sticky="w", pady=(9, 3))
    notes_entry = ttk.Entry(form_frame, textvariable=tracker.form["notes"])
    notes_entry.grid(row=3, column=0, columnspan=len(fields), sticky="ew")


def build_buttons(tracker, tab):
    button_row = ttk.Frame(tab)
    button_row.pack(fill="x", pady=(0, 10))

    tracker.add_button = ttk.Button(button_row, text="Add Record", command=tracker.save_record)
    tracker.add_button.grid(row=0, column=0, padx=(0, 6))

    tracker.edit_button = ttk.Button(
        button_row, text="Edit Record", command=lambda: tracker.save_record(edit=True)
    )
    tracker.edit_button.grid(row=0, column=1, padx=(0, 6))

    tracker.delete_button = ttk.Button(button_row, text="Delete Record", command=tracker.delete_records)
    tracker.delete_button.grid(row=0, column=2, padx=(0, 6))

    tracker.delete_all_button = ttk.Button(
        button_row, text="Delete All Records", command=lambda: tracker.delete_records(delete_all=True)
    )
    tracker.delete_all_button.grid(row=0, column=3, padx=(0, 6))

    tracker.clear_button = ttk.Button(button_row, text="Clear Fields", command=tracker.clear_fields)
    tracker.clear_button.grid(row=0, column=4, padx=(0, 6))

    tracker.export_button = ttk.Button(button_row, text="Export CSV", command=tracker.export_records)
    tracker.export_button.grid(row=0, column=5, padx=(0, 6))


def build_table(tracker, tab):
    table_frame = ttk.Frame(tab)
    table_frame.pack(fill="both", expand=True)
    tracker.table = ttk.Treeview(table_frame, columns=tuple(COLUMNS), show="headings", selectmode="browse")
    for name, (label, width) in COLUMNS.items():
        tracker.table.heading(name, text=label)
        tracker.table.column(
            name, width=width, minwidth=60, stretch=name == "notes", anchor="e" if name == "cars" else "w"
        )
    tracker.table.bind("<<TreeviewSelect>>", tracker.select_record)
    scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=tracker.table.yview)
    tracker.table.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side="right", fill="y")
    tracker.table.pack(side="left", fill="both", expand=True)


def build_statistics_tab(tracker, tab):
    statistics = ttk.Frame(tab)
    statistics.pack(fill="x", pady=(0, 8))
    tracker.statistics = {}
    initial_stats, _ = summarize([])
    for position, label in enumerate(initial_stats):
        row, column = divmod(position, 3)
        statistics.columnconfigure(column, weight=1)
        value = tk.StringVar()
        tracker.statistics[label] = value
        ttk.Label(statistics, textvariable=value).grid(row=row, column=column, padx=(0, 12), pady=4, sticky="w")

    tracker.figure = Figure(figsize=(9, 4), layout="constrained")
    tracker.canvas = FigureCanvasTkAgg(tracker.figure, master=tab)
    tracker.canvas.get_tk_widget().pack(fill="both", expand=True)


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
        tracker = WalkTracker(root, database, draw_charts)
        build_window(tracker)
        tracker.refresh()
        root.mainloop()
    finally:
        database.close()


if __name__ == "__main__":
    main()
