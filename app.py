from tkinter import ttk

from tracker import run_app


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


if __name__ == "__main__":
    run_app(build_buttons)
