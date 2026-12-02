import sqlite3
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import messagebox, ttk

from traffic_tracker.analysis import build_figure, load_frame
from traffic_tracker.storage import ROOT, WEATHER, add_observation, initialise_csv, sync_database, today


COLUMNS = {
    "date": ("Date", 90), "start_time": ("Time", 60), "location": ("Location", 180),
    "duration_minutes": ("Minutes", 63), "cars": ("Cars", 52), "bikes": ("Bikes", 52),
    "buses": ("Buses", 52), "pedestrians": ("Pedestrians", 90), "weather": ("Weather", 75),
}
SOURCES = ("My observations", "Demo data")
ALL_WEATHER = "All weather"
DATA_ERRORS = (ValueError, OSError, sqlite3.Error)


class TrafficTracker(ttk.Frame):
    def __init__(self, root, data_dir, demo_db):
        super().__init__(root, padding=16)
        self.pack(fill="both", expand=True)
        self.csv_path = data_dir / "observations.csv"
        self.demo_csv = ROOT / "data" / "synthetic_observations.csv"
        self.db_path = data_dir / "traffic.sqlite3"
        self.demo_db = demo_db
        self.frame = None
        self.status = tk.StringVar()

        toolbar = ttk.Frame(self)
        toolbar.pack(fill="x", pady=(0, 12))
        ttk.Label(toolbar, text="Data").pack(side="left", padx=(0, 6))
        self.source = ttk.Combobox(toolbar, values=SOURCES, state="readonly", width=17)
        self.source.current(0)
        self.source.pack(side="left")
        self.source.bind("<<ComboboxSelected>>", lambda event: self.load_data())
        self.add_button = ttk.Button(toolbar, text="Add count", command=self.open_entry)
        self.add_button.pack(side="right")
        self.chart_button = ttk.Button(toolbar, text="Charts", command=self.open_charts)
        self.chart_button.pack(side="right", padx=(0, 6))

        filters = ttk.Frame(self)
        filters.pack(fill="x", pady=(0, 10))
        ttk.Label(filters, text="Location").pack(side="left", padx=(0, 6))
        self.location = ttk.Combobox(filters, width=23)
        self.location.pack(side="left", padx=(0, 12))
        ttk.Label(filters, text="Weather").pack(side="left", padx=(0, 6))
        self.weather = ttk.Combobox(filters, values=(ALL_WEATHER, *WEATHER), state="readonly", width=12)
        self.weather.pack(side="left")
        ttk.Button(filters, text="Apply filters", command=self.refresh).pack(side="left", padx=6)
        ttk.Button(filters, text="Clear", command=self.clear_filters).pack(side="left")
        self.location.bind("<Return>", lambda event: self.refresh())

        table_frame = ttk.Frame(self)
        table_frame.pack(fill="both", expand=True)
        table_frame.columnconfigure(0, weight=1)
        table_frame.rowconfigure(0, weight=1)
        self.table = ttk.Treeview(table_frame, columns=tuple(COLUMNS), show="headings")
        for field, (label, width) in COLUMNS.items():
            self.table.heading(field, text=label)
            self.table.column(field, width=width, minwidth=width, stretch=field == "location",
                              anchor="w" if field in ("date", "location", "weather") else "e")
        vertical = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)
        horizontal = ttk.Scrollbar(table_frame, orient="horizontal", command=self.table.xview)
        self.table.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.table.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        ttk.Label(self, textvariable=self.status).pack(anchor="w", pady=(8, 0))
        self.load_data()

    def load_data(self, saved=False):
        demo = self.source.get() == SOURCES[1]
        self.active_db = self.demo_db if demo else self.db_path
        self.add_button.state(["disabled"] if demo else ["!disabled"])
        self.location.configure(values=())
        self.location.set("")
        self.weather.current(0)
        try:
            csv_path = self.demo_csv if demo else self.csv_path
            if not demo:
                initialise_csv(csv_path)
            sync_database(csv_path, self.active_db)
            frame = load_frame(self.active_db)
        except DATA_ERRORS as error:
            self.ready = False
            self.show_rows(None, "Could not load counts.")
            detail = f"The count was saved to CSV.\n\n{error}" if saved else str(error)
            messagebox.showerror("Could not load counts", detail, parent=self)
            return
        self.ready = True
        self.location.configure(values=("", *sorted(frame["location"].unique(), key=str.casefold)))
        empty = "No demo counts available." if demo else "No observations yet. Choose Add count to start."
        self.show_rows(frame, empty)
        if saved:
            self.status.set(f"Count saved. {self.status.get()}")

    def clear_filters(self):
        self.location.set("")
        self.weather.current(0)
        self.refresh()

    def refresh(self):
        if not self.ready:
            self.load_data()
            return
        try:
            frame = load_frame(self.active_db, {
                "location": self.location.get().strip(),
                "weather": "" if self.weather.get() == ALL_WEATHER else self.weather.get(),
            })
        except DATA_ERRORS as error:
            messagebox.showerror("Could not filter counts", str(error), parent=self)
            return
        self.show_rows(frame, "No counts match these filters.")

    def show_rows(self, frame, empty_message):
        self.frame = frame
        self.table.delete(*self.table.get_children())
        if frame is None or frame.empty:
            self.status.set(empty_message)
            self.chart_button.state(["disabled"])
            return
        for values in frame[list(COLUMNS)].itertuples(index=False, name=None):
            self.table.insert("", "end", values=values)
        noun = "count" if len(frame) == 1 else "counts"
        demo = "demo " if self.source.get() == SOURCES[1] else ""
        self.status.set(f"{len(frame)} {demo}{noun}")
        self.chart_button.state(["!disabled"])

    def open_entry(self):
        window = tk.Toplevel(self)
        window.title("Add traffic count")
        window.transient(self.winfo_toplevel())
        window.resizable(False, False)
        form = ttk.Frame(window, padding=16)
        form.pack()
        entries = {}
        labels = {key: title for key, (title, _) in COLUMNS.items()}
        labels.update(date="Date (YYYY-MM-DD)", start_time="Start time (HH:MM)", notes="Notes (optional)")
        defaults = {"date": today(), "duration_minutes": "5", "weather": "dry"}
        for row, (key, label) in enumerate(labels.items()):
            ttk.Label(form, text=label).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=3)
            if key == "weather":
                entry = ttk.Combobox(form, values=WEATHER, state="readonly")
                entry.set(defaults[key])
            else:
                entry = ttk.Entry(form, width=28)
                entry.insert(0, defaults.get(key, ""))
            entry.grid(row=row, column=1, sticky="ew", pady=3)
            entries[key] = entry

        def save():
            try:
                add_observation(self.csv_path, {key: entry.get() for key, entry in entries.items()})
            except DATA_ERRORS as error:
                messagebox.showerror("Could not save count", str(error), parent=window)
                return
            window.destroy()
            self.load_data(saved=True)

        actions = ttk.Frame(form)
        actions.grid(row=len(labels), column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(actions, text="Cancel", command=window.destroy).pack(side="left", padx=(0, 6))
        ttk.Button(actions, text="Save count", command=save).pack(side="left")
        window.bind("<Escape>", lambda event: window.destroy())
        window.bind("<Return>", lambda event: save())
        window.grab_set()
        entries["start_time"].focus_set()

    def open_charts(self):
        from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

        figure = build_figure(self.frame)
        window = tk.Toplevel(self)
        window.title(f"Traffic charts · {self.source.get()}")
        window.minsize(630, 440)
        canvas = FigureCanvasTkAgg(figure, master=window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="both", expand=True)


if __name__ == "__main__":
    root = tk.Tk()
    root.title("Traffic Tracker")
    root.geometry("820x490")
    root.minsize(760, 380)
    with TemporaryDirectory(prefix="traffic-tracker-") as temporary:
        TrafficTracker(root, ROOT / "data", Path(temporary) / "demo.sqlite3")
        root.mainloop()
