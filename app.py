import sqlite3
import tkinter as tk
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from statistics import pstdev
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
)


DATABASE = Path(__file__).resolve().with_name("car_counts.sqlite3")
COLUMNS = {
    "date": ("Date", 105),
    "time": ("Time", 70),
    "destination": ("Destination", 110),
    "cars": ("Cars", 70),
    "notes": ("Notes", 280),
    "mood": ("Mood", 120),
}


class WalkTracker:
    def __init__(self, root, database):
        self.root = root
        self.database = database
        self.form = {column: tk.StringVar(root) for column in COLUMNS}
        self.records = {}

        tabs = ttk.Notebook(root)
        tabs.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        records_tab = ttk.Frame(tabs, padding=12)
        statistics_tab = ttk.Frame(tabs, padding=12)
        tabs.add(records_tab, text="Records")
        tabs.add(statistics_tab, text="Statistics")

        self.build_form(records_tab)
        self.build_buttons(records_tab)
        self.build_table(records_tab)
        self.build_statistics(statistics_tab)
        self.status = ttk.Label(root)
        self.status.pack(anchor="w", padx=24, pady=8)
        self.refresh()

    def build_form(self, tab):
        form = ttk.Frame(tab)
        form.pack(fill="x", pady=(0, 10))
        date = ttk.Entry(form, textvariable=self.form["date"], width=15)
        time = ttk.Entry(form, textvariable=self.form["time"], width=10)
        destination = ttk.Combobox(
            form, textvariable=self.form["destination"], values=DESTINATIONS, state="readonly", width=13
        )
        self.cars_entry = ttk.Entry(form, textvariable=self.form["cars"], width=13)
        mood = ttk.Combobox(form, textvariable=self.form["mood"], values=MOODS, width=15)
        fields = (
            ("Date (YYYY-MM-DD)", date),
            ("Time (HH:MM)", time),
            ("Destination", destination),
            ("Cars observed", self.cars_entry),
            ("Mood (optional)", mood),
        )
        for column, (label, field) in enumerate(fields):
            ttk.Label(form, text=label).grid(row=0, column=column, sticky="w", padx=(0, 16))
            field.grid(row=1, column=column, sticky="w", padx=(0, 16), pady=(3, 0))

        ttk.Label(form, text="Notes (optional)").grid(row=2, column=0, sticky="w", pady=(9, 3))
        notes = ttk.Entry(form, textvariable=self.form["notes"])
        notes.grid(row=3, column=0, columnspan=len(fields), sticky="ew")

    def build_buttons(self, tab):
        buttons = ttk.Frame(tab)
        buttons.pack(fill="x", pady=(0, 10))
        self.add_button = ttk.Button(buttons, text="Add Record", command=self.save_walk)
        self.edit_button = ttk.Button(buttons, text="Edit Record", command=self.edit_selected)
        self.delete_button = ttk.Button(buttons, text="Delete Record", command=self.delete_selected)
        self.delete_all_button = ttk.Button(buttons, text="Delete All Records", command=self.delete_all)
        self.clear_button = ttk.Button(buttons, text="Clear Fields", command=self.clear_fields)
        self.export_button = ttk.Button(buttons, text="Export CSV", command=self.export_walks)
        for button in buttons.winfo_children():
            button.pack(side="left", padx=(0, 6))

    def build_table(self, tab):
        table_frame = ttk.Frame(tab)
        table_frame.pack(fill="both", expand=True)
        self.table = ttk.Treeview(table_frame, columns=tuple(COLUMNS), show="headings", selectmode="browse")
        for column, (title, width) in COLUMNS.items():
            self.table.heading(column, text=title)
            self.table.column(
                column, width=width, minwidth=60, stretch=column == "notes", anchor="e" if column == "cars" else "w"
            )
        scrollbar = ttk.Scrollbar(table_frame, command=self.table.yview)
        scrollbar.pack(side="right", fill="y")
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", self.select_walk)

    def build_statistics(self, tab):
        self.stats = ttk.Frame(tab)
        self.stats.pack(fill="x", pady=(0, 8))
        for column in range(3):
            self.stats.columnconfigure(column, weight=1)

        self.figure = Figure(figsize=(9, 4), layout="constrained")
        self.canvas = FigureCanvasTkAgg(self.figure, master=tab)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)

    def refresh(self, message=""):
        walks = fetch_records(self.database)
        self.records = {str(walk["id"]): walk for walk in walks}
        self.table.delete(*self.table.get_children())
        for walk_id, walk in self.records.items():
            values = [walk[column] for column in COLUMNS]
            self.table.insert("", "end", iid=walk_id, values=values)
        self.clear_fields()
        self.delete_all_button.configure(state="normal" if walks else "disabled")

        frame = pd.DataFrame(walks, columns=["id", *COLUMNS])
        counts = frame["cars"].tolist()
        averages = {}
        for destination, car_counts in frame.groupby("destination")["cars"]:
            averages[destination] = Fraction(sum(car_counts.tolist()), len(car_counts))
        for label in self.stats.winfo_children():
            label.destroy()
        for index, (name, value) in enumerate(summary(counts, averages).items()):
            label = ttk.Label(self.stats, text=f"{name}: {value}")
            label.grid(row=index // 3, column=index % 3, sticky="w", padx=(0, 12), pady=4)
        draw_charts(self.figure, frame, averages)
        self.canvas.draw_idle()

        count = f"{len(walks)} records" if walks else "No observations yet."
        self.status.configure(text=f"{message}  {count}" if message else count)

    def selected_walk(self):
        selected = self.table.selection()
        if selected:
            return self.records.get(selected[0])
        return None

    def select_walk(self, event=None):
        walk = self.selected_walk()
        state = "normal" if walk else "disabled"
        self.edit_button.configure(state=state)
        self.delete_button.configure(state=state)
        if walk:
            for column, field in self.form.items():
                field.set(walk[column])

    def clear_fields(self):
        self.table.selection_remove(*self.table.selection())
        now = datetime.now()
        self.form["date"].set(now.strftime("%Y-%m-%d"))
        self.form["time"].set(now.strftime("%H:%M"))
        self.form["destination"].set(DESTINATIONS[0])
        for column in ("cars", "notes", "mood"):
            self.form[column].set("")
        self.select_walk()
        self.cars_entry.focus_set()

    def save_walk(self, walk_id=None):
        try:
            date = self.form["date"].get()
            time = self.form["time"].get()
            when = datetime.fromisoformat(f"{date}T{time}")
            walk = (
                when.date().isoformat(), when.strftime("%H:%M"), self.form["destination"].get(),
                int(self.form["cars"].get()), self.form["notes"].get(), self.form["mood"].get(),
            )
            if walk_id is None:
                add_record(self.database, walk)
                message = "Record added."
            else:
                edit_record(self.database, walk_id, walk)
                message = "Record updated."
        except ValueError:
            messagebox.showerror(
                "Could not save record", "Enter a date (YYYY-MM-DD), time (HH:MM), and whole car count.",
                parent=self.root,
            )
            return
        except (OverflowError, sqlite3.Error) as error:
            messagebox.showerror("Could not save record", str(error), parent=self.root)
            return
        self.refresh(message)

    def edit_selected(self):
        walk = self.selected_walk()
        if walk:
            self.save_walk(walk["id"])

    def delete_selected(self):
        walk = self.selected_walk()
        if walk and messagebox.askyesno("Confirm deletion", "Delete the selected record?", parent=self.root):
            self.remove_walks(walk["id"])

    def delete_all(self):
        if messagebox.askyesno("Confirm deletion", "Delete every saved record?", parent=self.root):
            self.remove_walks()

    def remove_walks(self, walk_id=None):
        try:
            if walk_id is None:
                delete_all_records(self.database)
                message = "All records deleted."
            else:
                delete_record(self.database, walk_id)
                message = "Record deleted."
        except (ValueError, sqlite3.Error) as error:
            messagebox.showerror("Could not delete records", str(error), parent=self.root)
            return
        self.refresh(message)

    def export_walks(self):
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="Export observations", initialfile="car_observations.csv",
            defaultextension=".csv", filetypes=[("CSV files", "*.csv")],
        )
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
        self.status.configure(text=f"Exported to {path.name}.")


def summary(counts, averages):
    highest = "—"
    if averages:
        highest = max(averages, key=averages.get)
        if len(averages) == 2 and averages["Lidl"] == averages["Centra"]:
            highest = "Tie"

    total = sum(counts)
    return {
        "Total observations": len(counts),
        "Total cars": f"{total:,}",
        "Average per trip": f"{total / len(counts):.1f}" if counts else "—",
        "Average for Lidl": f"{float(averages['Lidl']):.1f}" if "Lidl" in averages else "—",
        "Average for Centra": f"{float(averages['Centra']):.1f}" if "Centra" in averages else "—",
        "Minimum": f"{min(counts):,}" if counts else "—",
        "Maximum": f"{max(counts):,}" if counts else "—",
        "Standard deviation": f"{pstdev(counts):.1f}" if counts else "—",
        "Highest average": highest,
    }


def draw_charts(figure, frame, averages):
    figure.clear()
    bar, line, histogram = figure.subplots(1, 3)
    bar.set(title="Average by destination", ylabel="Cars per trip")
    line.set(title="Cars over time", ylabel="Cars")
    histogram.set(title="Distribution of car counts", xlabel="Cars per trip", ylabel="Trips")
    if frame.empty:
        for chart in (bar, line, histogram):
            chart.text(0.5, 0.5, "No records", transform=chart.transAxes, ha="center", va="center")
            chart.set(xticks=[], yticks=[])
        return

    # The left graph shows one bar per destination, using the averages from pandas.
    destinations = [name for name in DESTINATIONS if name in averages]
    bar.bar(destinations, [float(averages[name]) for name in destinations], width=0.6, color=("tab:blue", "tab:orange"))
    bar.set_ylim(bottom=0)

    # Each dot in the middle graph is one walk, in date and time order.
    walks = frame.sort_values(["date", "time", "id"])
    times = [datetime.fromisoformat(f"{day}T{time}") for day, time in zip(walks["date"], walks["time"])]
    line.plot(times, walks["cars"], marker="o", markersize=3)
    first, last = times[0], times[-1]
    ticks = [first] if first == last else [first, first + (last - first) / 2, last]
    line.set_xticks(ticks, [time.strftime("%d %b %Y\n%H:%M") for time in ticks], fontsize=8)
    line.yaxis.set_major_locator(MaxNLocator(integer=True))

    # The right graph counts how many walks fall into each range of car counts.
    cars = frame["cars"]
    lowest = int(cars.min())
    span = int(cars.max()) - lowest
    bins = [count - 0.5 for count in range(span + 2)] if span < 10 else 10
    # Shift to zero so nearby large counts can still land in separate bins.
    histogram.hist(cars - lowest, bins=bins, edgecolor="white")
    histogram.xaxis.set_major_locator(MaxNLocator(integer=True))
    histogram.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{lowest + int(value):,}"))
    histogram.yaxis.set_major_locator(MaxNLocator(integer=True))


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
