import sqlite3
import tkinter as tk
from pathlib import Path

folder = Path(__file__).resolve().parent
db = sqlite3.connect(folder / "car_counts.sqlite3")
db.execute("""CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    time TEXT NOT NULL,
    destination TEXT NOT NULL CHECK (destination IN ('Lidl', 'Centra')),
    cars INTEGER NOT NULL CHECK (typeof(cars) = 'integer' AND cars >= 0),
    notes TEXT NOT NULL DEFAULT '',
    mood TEXT NOT NULL DEFAULT ''
)""")

window = tk.Tk()
window.title("Lidl and Centra Walks")

names = ["date", "time", "destination", "cars", "notes", "mood"]
boxes = []
for number, name in enumerate(names):
    tk.Label(window, text=name).grid(row=0, column=number)
    box = tk.Entry(window, width=13)
    box.grid(row=1, column=number)
    boxes.append(box)

def get_texts():
    return [box.get() for box in boxes]

def add_walk():
    db.execute(
        "INSERT INTO records (date, time, destination, cars, notes, mood) VALUES (?, ?, ?, ?, ?, ?)",
        get_texts(),
    )
    db.commit()

tk.Button(window, text="Add", command=add_walk).grid(row=2, column=0)

window.mainloop()
