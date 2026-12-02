"""Traffic analysis and charts from SQLite observations."""

import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pandas as pd
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator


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


def build_figure(frame: pd.DataFrame) -> Figure | None:
    """Build four charts for the current selection."""
    if frame.empty:
        return None

    figure = Figure(figsize=(10, 6), layout="constrained")
    timeline, weather, distribution, relationship = figure.subplots(2, 2).flat
    green = "#346b52"
    roads = frame["road_users_per_minute"]
    locations = frame.groupby(frame["location"].str.casefold())
    if locations.ngroups <= 5:
        for _, group in locations:
            timeline.scatter(group["timestamp"], group["road_users_per_minute"], s=16,
                             label=group["location"].iloc[0])
        if locations.ngroups > 1:
            timeline.legend(fontsize=8, loc="best")
    else:
        timeline.scatter(frame["timestamp"], roads, s=16, color=green)
        timeline.set_xlabel("All locations. Filter by location for a closer look.")
    first, last = frame["timestamp"].min(), frame["timestamp"].max()
    if first == last:
        pad = timedelta(minutes=5)
        timeline.set_xlim(first - pad, last + pad)
    dates = AutoDateLocator(minticks=3, maxticks=5)
    timeline.xaxis.set_major_locator(dates)
    timeline.xaxis.set_major_formatter(ConciseDateFormatter(dates))
    timeline.set(title="Traffic over time", ylabel="Road users per minute")

    by_weather = rates_by(frame, "weather")
    labels = [f"{name.title()} (n={int(count)})"
              for name, count in by_weather["windows"].items()]
    weather.barh(labels, by_weather["pedestrians_per_minute"], color=green)
    weather.set(title="Pedestrians by weather", xlabel="Pedestrians per minute",
                xlim=(0, max(1, by_weather["pedestrians_per_minute"].max() * 1.08)))

    distribution.hist(roads, bins=min(12, frame.shape[0]), range=(0, max(1, roads.max())),
                      color=green, edgecolor="white")
    distribution.yaxis.set_major_locator(MaxNLocator(integer=True))
    distribution.set(title="Distribution of traffic rates", xlabel="Road users per minute",
                     ylabel="Observation windows")

    minutes = frame["duration_minutes"]
    relationship.scatter(frame["cars"] / minutes, frame["bikes"] / minutes,
                         s=18, color=green, alpha=0.7)
    relationship.set(title="Cars and bikes", xlabel="Cars per minute", ylabel="Bikes per minute")
    return figure
