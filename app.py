import csv
import sqlite3
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

folder = Path(__file__).resolve().parent
database = (folder / "starter.sqlite3").as_uri()
db = sqlite3.connect(database + "?mode=rw", uri=True)

window = tk.Tk()
window.title("Lidl and Centra Walks")

names = ["date", "time", "destination", "cars", "notes", "mood"]
boxes = []
for number, name in enumerate(names):
    tk.Label(window, text=name).grid(row=0, column=number)
    box = tk.Entry(window, width=13)
    box.grid(row=1, column=number)
    boxes.append(box)

column_widths = [12, 7, 13, 6, 25, 8]
list_font = ("Courier", 13)


def make_line(items):
    line = ""
    for item, width in zip(items, column_widths):
        text = str(item)[: width - 1]
        line = line + text.ljust(width)
    return line


tk.Label(window, text=make_line(names), font=list_font, anchor="w").grid(row=3, column=0, columnspan=6, sticky="w")

walk_list = tk.Listbox(window, width=80, height=10, font=list_font, exportselection=False)
walk_list.grid(row=4, column=0, columnspan=6, sticky="ew")

ids = []

figure = Figure(figsize=(8, 3), layout="constrained")
canvas = FigureCanvasTkAgg(figure, master=window)
canvas.get_tk_widget().grid(row=5, column=0, columnspan=6)


def show_walks():
    walk_list.delete(0, "end")
    ids.clear()
    for row in db.execute("SELECT * FROM records ORDER BY date DESC, time DESC"):
        ids.append(row[0])
        walk_list.insert("end", make_line(row[1:]))

    draw_graphs()


def draw_graphs():
    figure.clear()
    bar_graph, line_graph, hist_graph = figure.subplots(1, 3)
    bar_graph.set_title("Average by destination")
    line_graph.set_title("Cars by walk (date order)")
    hist_graph.set_title("Car count distribution")

    averages = db.execute("SELECT destination, AVG(cars) FROM records GROUP BY destination").fetchall()
    places = [row[0] for row in averages]
    values = [row[1] for row in averages]
    bar_graph.bar(places, values)

    cars = [row[0] for row in db.execute("SELECT cars FROM records ORDER BY date, time, id")]
    line_graph.plot(cars, marker="o")
    hist_graph.hist(cars, edgecolor="white")

    canvas.draw()


def get_texts():
    return [box.get() for box in boxes]


def set_texts(texts):
    for box, text in zip(boxes, texts):
        box.delete(0, "end")
        box.insert(0, text)


def picked_id():
    picked = walk_list.curselection()
    if picked:
        return ids[picked[0]]
    return None


def add_walk():
    db.execute(
        "INSERT INTO records (date, time, destination, cars, notes, mood) VALUES (?, ?, ?, ?, ?, ?)",
        get_texts(),
    )
    db.commit()
    show_walks()


def edit_walk():
    walk_id = picked_id()
    if walk_id is None:
        return
    db.execute(
        "UPDATE records SET date=?, time=?, destination=?, cars=?, notes=?, mood=? WHERE id=?",
        get_texts() + [walk_id],
    )
    db.commit()
    show_walks()


def delete_walk():
    walk_id = picked_id()
    if walk_id is None:
        return
    db.execute("DELETE FROM records WHERE id=?", [walk_id])
    db.commit()
    show_walks()


def clear_boxes():
    walk_list.selection_clear(0, "end")
    now = datetime.now()
    set_texts([now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), "Lidl", "", "", ""])


def pick_walk(event):
    walk_id = picked_id()
    if walk_id is not None:
        row = db.execute("SELECT * FROM records WHERE id=?", [walk_id]).fetchone()
        set_texts(row[1:])


def export_csv():
    filename = filedialog.asksaveasfilename(
        parent=window,
        initialfile="walks.csv",
        defaultextension=".csv",
        filetypes=[("CSV files", "*.csv")],
    )
    if not filename:
        return
    if Path(filename).suffix.lower() != ".csv":
        messagebox.showerror("Export CSV", "Choose a filename ending in .csv.", parent=window)
        return
    try:
        rows = db.execute("SELECT * FROM records ORDER BY date DESC, time DESC, id DESC").fetchall()
        with open(filename, "w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output)
            writer.writerow(["id", *names])
            writer.writerows(rows)
    except (OSError, sqlite3.Error) as error:
        messagebox.showerror("Export CSV", str(error), parent=window)


tk.Button(window, text="Add", command=add_walk).grid(row=2, column=0)
tk.Button(window, text="Edit", command=edit_walk).grid(row=2, column=1)
tk.Button(window, text="Delete", command=delete_walk).grid(row=2, column=2)
tk.Button(window, text="Clear", command=clear_boxes).grid(row=2, column=3)
tk.Button(window, text="Export CSV", command=export_csv).grid(row=2, column=4)

walk_list.bind("<<ListboxSelect>>", pick_walk)

clear_boxes()
show_walks()
window.mainloop()
