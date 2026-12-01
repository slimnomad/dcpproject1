import sqlite3
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

folder = Path(__file__).resolve().parent
db = sqlite3.connect(folder / "car_counts.sqlite3", uri=True, isolation_level=None)
with db:
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM sqlite_schema WHERE name='records'").fetchone():
        starter = (folder / "starter.sqlite3").as_uri() + "?mode=ro"
        db.execute("ATTACH DATABASE ? AS starter", (starter,))
        schema = db.execute("SELECT sql FROM starter.sqlite_schema WHERE name='records'").fetchone()[0]
        db.execute(schema)
        db.execute("INSERT INTO records SELECT * FROM starter.records")
root = tk.Tk()
root.title("Lidl and Centra Walks")
root.report_callback_exception = lambda kind, error, trace: messagebox.showerror("Lidl and Centra Walks", str(error))
columns = ("date", "time", "destination", "cars", "notes", "mood")
fields = {name: tk.StringVar() for name in columns}
for column, (name, value) in enumerate(fields.items()):
    ttk.Label(root, text=name.title()).grid(row=0, column=column, sticky="w")
    ttk.Entry(root, textvariable=value, width=13).grid(row=1, column=column)
buttons = ttk.Frame(root)
buttons.grid(row=2, columnspan=6, sticky="w")
table = ttk.Treeview(root, columns=columns, show="headings", selectmode="browse", height=8)
for name in columns:
    table.heading(name, text=name.title())
    table.column(name, width=140)
table.grid(row=3, columnspan=6, sticky="nsew")
root.rowconfigure(3, weight=1)
figure = Figure(figsize=(8, 3), layout="constrained")
canvas = FigureCanvasTkAgg(figure, master=root)
canvas.get_tk_widget().grid(row=4, columnspan=6, sticky="nsew")

def refresh():
    walks = pd.read_sql_query("SELECT * FROM records ORDER BY date, time, id", db)
    table.delete(*table.get_children())
    for row in walks.itertuples(index=False, name=None):
        table.insert("", 0, iid=row[0], values=row[1:])
    figure.clear()
    bar, line, hist = figure.subplots(1, 3)
    for chart, title in zip((bar, line, hist), ("Average by destination", "Cars by walk (date order)", "Car count distribution")):
        chart.set_title(title)
    if len(walks):
        average = walks.groupby("destination")["cars"].mean()
        bar.bar(average.index, average)
        line.plot(walks["cars"].tolist(), marker="o")
        lowest = int(walks["cars"].min())
        hist.hist(walks["cars"] - lowest, edgecolor="white")
        hist.xaxis.set_major_formatter(lambda offset, _: f"{lowest + offset:g}")
    canvas.draw_idle()

def write(sql, values=()):
    db.execute(sql, values)
    refresh()
def form_values():
    return [field.get() for field in fields.values()]
def add():
    write("INSERT INTO records (date,time,destination,cars,notes,mood) VALUES (?,?,?,?,?,?)", form_values())
def edit():
    if table.selection():
        write("UPDATE records SET date=?, time=?, destination=?, cars=?, notes=?, mood=? WHERE id=?",
              (*form_values(), *table.selection()))
def delete(everything=False):
    selected = table.selection()
    if (everything or selected) and messagebox.askyesno("Delete", "Delete all walks?" if everything else "Delete this walk?"):
        sql = "DELETE FROM records" if everything else "DELETE FROM records WHERE id=?"
        write(sql, () if everything else selected)

def show_record(event):
    if table.selection():
        row = db.execute("SELECT * FROM records WHERE id=?", table.selection()).fetchone()
        if row:
            fill_fields(row[1:])
def clear_fields():
    table.selection_remove(*table.selection())
    now = datetime.now()
    fill_fields((now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), "Lidl", "", "", ""))
def fill_fields(values):
    for field, value in zip(fields.values(), values):
        field.set(value)
def export():
    filename = filedialog.asksaveasfilename(defaultextension=".csv")
    if filename:
        pd.read_sql_query("SELECT * FROM records ORDER BY date DESC, time DESC, id DESC", db).to_csv(filename, index=False)

table.bind("<<TreeviewSelect>>", show_record)
for label, action in (("Add Record", add), ("Edit Record", edit),
                      ("Delete Record", delete), ("Delete All Records", lambda: delete(True)),
                      ("Clear Fields", clear_fields), ("Export CSV", export)):
    ttk.Button(buttons, text=label, command=action).pack(side="left")
clear_fields()
refresh()
root.mainloop()
db.close()
