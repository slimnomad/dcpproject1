"""Run the Traffic Tracker: python3 main.py (menu) or see --help."""

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

from traffic_tracker.analysis import create_charts, load_frame, summary_text
from traffic_tracker.storage import (
    FIELDS, ROOT, WEATHER, add_observation, initialise_csv, sync_database,
    today, validate_observation,
)


def iso_date(value: str) -> str:
    """Validate command-line date filters before querying SQLite."""
    try:
        if date.fromisoformat(value).isoformat() != value:
            raise ValueError
    except ValueError as exc:
        raise argparse.ArgumentTypeError("Use a calendar date in YYYY-MM-DD format") from exc
    return value


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(description="Record and explore manually counted traffic.")
    cli.add_argument("--csv", type=Path, default=ROOT / "data" / "observations.csv",
                     help="Observation CSV (default: project data/observations.csv)")
    cli.add_argument("--db", type=Path, default=ROOT / "data" / "traffic.sqlite3",
                     help="Rebuildable SQLite database")
    cli.add_argument("--output-dir", type=Path, default=ROOT / "reports",
                     help="Directory for chart PNGs")
    commands = cli.add_subparsers(dest="command")
    for name, description in (
        ("init", "Create CSV header and database, preserving existing observations"),
        ("add", "Enter a manually collected observation"),
        ("import", "Validate CSV and synchronise SQLite"),
        ("menu", "Open the interactive menu (default)"),
    ):
        commands.add_parser(name, help=description)
    for name, description in (
        ("list", "List observation windows"),
        ("summary", "Show totals, rates and grouped analysis"),
        ("charts", "Save four PNG charts"),
    ):
        command = commands.add_parser(name, help=description)
        command.add_argument("--location", help="Exact location name, ignoring case")
        command.add_argument("--weather", choices=WEATHER)
        command.add_argument("--from-date", type=iso_date)
        command.add_argument("--to-date", type=iso_date)
    return cli


def ask(label: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    return input(f"{label}{suffix}: ").strip() or default


def enter_observation(csv_path: Path) -> None:
    """Collect inputs, let the user repair invalid fields, then save one CSV row."""
    print("\nEnter counts you actually recorded. Enter 0 for none; blank counts are not zero.")
    labels = {
        "date": "Date (YYYY-MM-DD)", "start_time": "Window START time (HH:MM)",
        "location": "Location (use the same name each time)",
        "duration_minutes": "Observed duration in minutes (1–60)",
        "cars": "Cars counted", "bikes": "Bicycles counted", "buses": "Buses counted",
        "pedestrians": "Pedestrians counted",
        "weather": "Weather (dry / rain / drizzle / snow)",
        "notes": "Notes (optional)",
    }
    defaults = {"date": today(), "duration_minutes": "5"}
    raw = {field: ask(labels[field], defaults.get(field, "")) for field in FIELDS}
    while True:
        try:
            validate_observation(raw)
            break
        except ValueError as exc:
            print(f"\nCheck your entry: {exc}")
            field = ask("Field to correct (e.g. cars), or 'cancel'")
            if field == "cancel":
                print("Entry cancelled. Nothing saved.")
                return
            if field in labels:
                raw[field] = ask(labels[field])
            else:
                print("Fields: " + ", ".join(FIELDS))
    add_observation(csv_path, raw)
    print(f"Saved your observation to {csv_path}")


def check_filters(filters: dict) -> dict:
    if filters.get("from_date") and filters.get("to_date"):
        if filters["from_date"] > filters["to_date"]:
            raise ValueError("from-date cannot be after to-date")
    return filters


def show_results(args, command: str, filters: dict) -> None:
    frame = load_frame(args.db, check_filters(filters))
    if frame.empty:
        print("No observations match. Add an observation or change your filters.")
        return
    if command == "list":
        print(frame[list(FIELDS)].to_string(index=False))
    elif command == "summary":
        print(summary_text(frame))
    elif command == "charts":
        for path in create_charts(frame, args.output_dir):
            print(f"Chart saved: {path}")


def menu(args) -> None:
    """Keep the menu running after input and file errors so entries can be corrected."""
    while True:
        print("\nTraffic Tracker\n"
              "1. Add an observation\n2. List observations\n3. Summary and analysis\n"
              "4. Generate charts\n5. Explore a filtered selection\n"
              "6. Validate CSV and reload database\n0. Exit")
        choice = input("Choose: ").strip()
        if choice == "0":
            return
        if choice not in ("1", "2", "3", "4", "5", "6"):
            print("Choose a number from 0 to 6.")
            continue
        try:
            count = sync_database(args.csv, args.db)
            if choice == "1":
                enter_observation(args.csv)
                sync_database(args.csv, args.db)
            elif choice == "6":
                print(f"Validated and loaded {count} observations. No duplicate imports.")
            elif choice == "5":
                filters = {
                    "location": ask("Location (blank = all)"),
                    "weather": ask("Weather: dry/rain/drizzle/snow (blank = all)").lower(),
                    "from_date": ask("From date YYYY-MM-DD (blank = any)"),
                    "to_date": ask("To date YYYY-MM-DD (blank = any)"),
                }
                for field in ("from_date", "to_date"):
                    if filters[field]:
                        iso_date(filters[field])
                if filters["weather"] and filters["weather"] not in WEATHER:
                    raise ValueError("Choose a listed weather category")
                print("\nActive filters:", {k: v for k, v in filters.items() if v} or "all observations")
                show_results(args, "list", filters)
                show_results(args, "summary", filters)
                if ask("Save charts for this selection? (y/N)").lower() == "y":
                    print("These replace charts with the same names in the output directory.")
                    show_results(args, "charts", filters)
            else:
                show_results(args, {"2": "list", "3": "summary", "4": "charts"}[choice], {})
        except (ValueError, argparse.ArgumentTypeError, OSError, sqlite3.Error) as exc:
            print(f"Error: {exc}")
            print("Correct the entry or CSV and try again. CSV is the main record; reload repairs the database.")


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    args.csv, args.db = args.csv.resolve(), args.db.resolve()
    if args.csv == args.db:
        print("Error: CSV and database must use different files.", file=sys.stderr)
        return 1
    try:
        filters = {name: getattr(args, name, None) for name in
                   ("location", "weather", "from_date", "to_date")}
        check_filters(filters)
        initialise_csv(args.csv)
        count = sync_database(args.csv, args.db)
        command = args.command or "menu"
        if command in ("init", "import"):
            print(f"CSV: {args.csv}\nDatabase: {args.db}\nValidated and loaded {count} observations.")
        elif command == "add":
            enter_observation(args.csv)
            sync_database(args.csv, args.db)
        elif command == "menu":
            menu(args)
        else:
            show_results(args, command, filters)
        return 0
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Completed CSV saves are kept.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
