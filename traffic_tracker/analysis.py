"""SQL-backed pandas summaries and headless matplotlib charts."""

import sqlite3
import os
from contextlib import closing
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from textwrap import fill
from threading import Lock

import pandas as pd

from .storage import COUNTS, ROOT

_WEB_CHART_LOCK = Lock()


def load_frame(db_path: Path, filters: dict | None = None) -> pd.DataFrame:
    """Read an optional selection using SQL parameters for all user input."""
    clauses, parameters = [], []
    for name, value in (filters or {}).items():
        if value is None or value == "":
            continue
        if name == "location":
            clauses.append("location = ? COLLATE NOCASE")
        elif name == "weather":
            clauses.append("weather = ?")
        elif name == "from_date":
            clauses.append("date >= ?")
        elif name == "to_date":
            clauses.append("date <= ?")
        else:
            raise ValueError(f"Unknown filter: {name}")
        parameters.append(value)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    with closing(sqlite3.connect(db_path)) as connection:
        frame = pd.read_sql_query(
            "SELECT * FROM observations" + where + " ORDER BY date, start_time, location",
            connection, params=parameters,
        )
    frame["timestamp"] = pd.to_datetime(frame["date"] + " " + frame["start_time"])
    frame["road_users"] = frame["cars"] + frame["bikes"] + frame["buses"]
    frame["road_users_per_minute"] = frame["road_users"] / frame["duration_minutes"]
    frame["pedestrians_per_minute"] = frame["pedestrians"] / frame["duration_minutes"]
    return frame


def rates_by(frame: pd.DataFrame, column: str) -> pd.DataFrame:
    """Compute pooled rates (total count / total observed minutes), not raw totals."""
    working = frame.copy()
    if column == "location":
        # Preserve the first spelling while combining location names case-insensitively.
        names = working["location"].groupby(working["location"].str.casefold()).first()
        working["location"] = working["location"].str.casefold().map(names)
    grouped = working.groupby(column).agg(
        windows=("id", "count"), minutes=("duration_minutes", "sum"),
        road_users=("road_users", "sum"), pedestrians=("pedestrians", "sum"),
        bikes=("bikes", "sum"),
    )
    grouped["road_users_per_minute"] = grouped["road_users"] / grouped["minutes"]
    grouped["pedestrians_per_minute"] = grouped["pedestrians"] / grouped["minutes"]
    grouped["bike_share_percent"] = (
        100 * grouped["bikes"] / grouped["road_users"].where(grouped["road_users"] != 0)
    )
    return grouped


def summary_text(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "No observations match. Add a count or change your filters."
    minutes = frame["duration_minutes"].sum()
    road_users = frame["road_users"].sum()
    totals = frame[list(COUNTS)].sum()
    bike_share = f"{100 * totals['bikes'] / road_users:.1f}%" if road_users else "N/A (no road users)"
    lines = [
        f"{len(frame)} observation windows across {frame['date'].nunique()} days",
        f"Dates: {frame['date'].min()} to {frame['date'].max()}",
        f"Minutes observed: {minutes:g}",
        "Counts: " + ", ".join(f"{name}={int(totals[name])}" for name in COUNTS),
        f"Road users per minute: {road_users / minutes:.2f} (cars + bikes + buses)",
        f"Pedestrians per minute: {totals['pedestrians'] / minutes:.2f}",
        f"Bikes as a share of counted road users: {bike_share}",
    ]
    for column in ("location", "weather"):
        grouped = rates_by(frame, column)[
            ["windows", "minutes", "road_users_per_minute", "pedestrians_per_minute", "bike_share_percent"]
        ]
        lines.extend([f"\nBy {column} (pooled rates; bicycle share is a percentage):",
                      grouped.round(2).to_string(na_rep="N/A")])
    working = frame.assign(hour=frame["timestamp"].dt.hour)
    lines.extend(["\nBy start hour:", rates_by(working, "hour").round(2).to_string(na_rep="N/A")])
    working = frame.assign(weekday=frame["timestamp"].dt.dayofweek)
    weekdays = rates_by(working, "weekday")
    weekdays.index = weekdays.index.map(
        dict(enumerate(("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")))
    )
    lines.extend(["\nBy day of week:", weekdays.round(2).to_string(na_rep="N/A")])
    lines.append("\nSmall samples and differences in location/time can explain apparent patterns.")
    return "\n".join(lines)


def create_charts(frame: pd.DataFrame, output_dir: Path) -> list[Path]:
    """Save four labelled PNGs without requiring a desktop display."""
    if frame.empty:
        return []
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mplconfig"))
    os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / ".mplconfig"))
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    output_dir.mkdir(parents=True, exist_ok=True)
    paths = []

    def save(figure, name):
        path = output_dir / name
        figure.tight_layout()
        figure.savefig(path, dpi=160)
        plt.close(figure)
        paths.append(path)

    with plt.rc_context({"axes.spines.top": False, "axes.spines.right": False}):
        figure, axis = plt.subplots(figsize=(10, 5))
        for location, group in frame.groupby(frame["location"].str.casefold()):
            axis.plot(group["timestamp"], group["road_users_per_minute"],
                      marker="o", linestyle="none", label=group["location"].iloc[0])
        axis.set(title="Traffic observation windows over time", xlabel="Local date and time",
                 ylabel="Road users per minute (cars + bikes + buses)")
        axis.legend(title="Location")
        figure.autofmt_xdate()
        save(figure, "traffic_over_time.png")

        figure, axis = plt.subplots(figsize=(10, 5))
        by_location = rates_by(frame, "location").sort_values("road_users_per_minute")
        labels = [f"{name} (n={int(row['windows'])})" for name, row in by_location.iterrows()]
        axis.barh(labels, by_location["road_users_per_minute"], color="#287a68")
        axis.set(title="Traffic by location", xlabel="Road users / total observed minutes",
                 ylabel="Location (n = observation windows)")
        save(figure, "traffic_by_location.png")

        figure, axis = plt.subplots(figsize=(8, 5))
        by_weather = rates_by(frame, "weather")
        labels = [f"{name}\n(n={int(row['windows'])})" for name, row in by_weather.iterrows()]
        axis.bar(labels, by_weather["pedestrians_per_minute"], color="#456d9e")
        axis.set(title="Pedestrian activity by observed weather",
                 xlabel="Weather (n = observation windows)",
                 ylabel="Pedestrians / total observed minutes")
        save(figure, "pedestrians_by_weather.png")

        figure, axis = plt.subplots(figsize=(8, 5))
        axis.hist(frame["road_users_per_minute"], bins=min(10, len(frame)),
                  color="#bb7a32", edgecolor="white")
        axis.set(title="Distribution of traffic rates", xlabel="Road users per minute",
                 ylabel="Number of observation windows")
        save(figure, "traffic_distribution.png")
    return paths


def render_web_charts(frame: pd.DataFrame) -> dict[str, tuple[bytes, bytes]]:
    """Render traffic and weather as (desktop, mobile) PNG pairs in memory."""
    if frame.empty:
        return {}

    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".mplconfig"))
    os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / ".mplconfig"))
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.dates import AutoDateLocator, DateFormatter
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator

    ink = "#293730"
    grid = "#e2e8e4"
    colours = ("#285e46", "#9b4c37", "#385b79", "#775574", "#7b601f", "#4e5551")
    markers = ("o", "s", "^", "D", "P", "X")
    locations = list(frame.groupby(frame["location"].str.casefold()))
    weather = rates_by(frame, "weather").sort_values("pedestrians_per_minute", ascending=False)

    def panel(width, height, compact):
        figure = Figure(figsize=(width, height), dpi=150, layout="constrained", facecolor="white")
        axis = figure.subplots()
        axis.tick_params(axis="both", labelsize=11 if compact else 12, colors=ink, length=0, pad=6)
        for spine in axis.spines.values():
            spine.set_visible(False)
        axis.set_axisbelow(True)
        return figure, axis

    def png(figure):
        with BytesIO() as output:
            FigureCanvasAgg(figure).print_png(output)
            return output.getvalue()

    def traffic_chart(compact):
        labels = [fill(group["location"].iloc[0], width=26 if compact else 34) for _, group in locations]
        columns = 1 if compact else min(2, len(locations))
        # Scale the legend space independently from the plot when there are more locations.
        legend_lines = sum(max(label.count("\n") + 1 for label in labels[i:i + columns])
                           for i in range(0, len(labels), columns))
        height = 3.15 + 0.25 * legend_lines
        figure, axis = panel(3.65 if compact else 7.0, height, compact)
        for index, (_, group) in enumerate(locations):
            colour = colours[index % len(colours)]
            marker = markers[(index + index // len(colours)) % len(markers)]
            axis.scatter(group["timestamp"], group["road_users_per_minute"], s=21 if compact else 30,
                         marker=marker, color=colour, alpha=0.82, linewidths=0,
                         clip_on=False, label=labels[index])

        first, last = frame["timestamp"].min(), frame["timestamp"].max()
        pad = max((last - first) * 0.04, timedelta(minutes=5))
        axis.set_xlim(first - pad, last + pad)
        axis.set_ylim(0, max(1, frame["road_users_per_minute"].max() * 1.10))
        locator = AutoDateLocator(minticks=3, maxticks=4 if compact else 7)
        if first.date() == last.date():
            date_format = "%H:%M"
            axis.set_xlabel(f"{first.day} {first:%b %Y}", color=ink)
        elif last - first < timedelta(days=2):
            date_format = "%d %b\n%H:%M"
        elif first.year != last.year:
            date_format = "%b %Y" if last - first >= timedelta(days=60) else "%d %b %y"
        else:
            date_format = "%d %b"
        axis.xaxis.set_major_locator(locator)
        axis.xaxis.set_major_formatter(DateFormatter(date_format))
        axis.yaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        axis.grid(axis="y", color=grid)
        axis.set_ylabel("Road users per min", fontsize=12 if compact else 13, color=ink)
        axis.legend(loc="lower left", bbox_to_anchor=(0, 1.02), ncols=columns, frameon=False,
                    fontsize=10 if compact else 11, labelcolor=ink, borderaxespad=0,
                    handletextpad=0.35, columnspacing=1.1)
        return png(figure)

    def weather_chart(compact):
        height = 1.45 + 0.53 * len(weather)
        figure, axis = panel(3.65 if compact else 5.1, height, compact)
        positions = range(len(weather))
        rates = weather["pedestrians_per_minute"]
        axis.barh(positions, rates, height=0.52, color="#44725c")
        axis.set_yticks(positions, [f"{name.title()}\n(n={int(row['windows']):,})"
                                   for name, row in weather.iterrows()])
        for position, rate in zip(positions, rates):
            axis.annotate(f"{rate:.2f}", (rate, position), xytext=(5, 0), textcoords="offset points",
                          va="center", fontsize=11 if compact else 12, color=ink)
        axis.set_xlim(0, max(1, rates.max() * (1.29 if compact else 1.23)))
        axis.set_ylim(len(weather) - 0.35, -0.65)
        axis.xaxis.set_major_locator(MaxNLocator(nbins=4, min_n_ticks=3))
        axis.grid(axis="x", color=grid)
        axis.set_xlabel("Pedestrians per min", fontsize=12 if compact else 13, color=ink)
        return png(figure)

    # Matplotlib shares font caches across figures, including on separate requests.
    with _WEB_CHART_LOCK:
        return {
            "traffic": (traffic_chart(False), traffic_chart(True)),
            "weather": (weather_chart(False), weather_chart(True)),
        }
