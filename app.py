import tkinter as tk

window = tk.Tk()
window.title("Lidl and Centra Walks")

names = ["date", "time", "destination", "cars", "notes", "mood"]
boxes = []
for number, name in enumerate(names):
    tk.Label(window, text=name).grid(row=0, column=number)
    box = tk.Entry(window, width=13)
    box.grid(row=1, column=number)
    boxes.append(box)

window.mainloop()
