from datetime import datetime
from fractions import Fraction

import pandas as pd
from matplotlib.ticker import FuncFormatter, MaxNLocator

from storage import DESTINATIONS


def destination_averages(frame):
    means = frame.groupby("destination")["cars"].agg(
        lambda counts: Fraction(sum(int(count) for count in counts), len(counts))
    )
    return means.reindex(DESTINATIONS)


def summarize(records):
    columns = ["id", "date", "time", "destination", "cars", "notes", "source"]
    frame = pd.DataFrame.from_records([dict(row) for row in records], columns=columns)
    cars = frame["cars"]
    means = destination_averages(frame)
    available = means.dropna()
    highest = available[available == available.max()].index
    winner = "Tie" if len(highest) > 1 else next(iter(highest), "—")

    stats = {
        "Total observations": str(len(frame)),
        "Total cars": f"{sum(int(count) for count in cars):,}",
        "Average per trip": f"{cars.mean():.1f}" if not frame.empty else "—",
        "Average for Lidl": f"{float(means['Lidl']):.1f}" if pd.notna(means['Lidl']) else "—",
        "Average for Centra": f"{float(means['Centra']):.1f}" if pd.notna(means['Centra']) else "—",
        "Minimum": f"{cars.min():,}" if not frame.empty else "—",
        "Maximum": f"{cars.max():,}" if not frame.empty else "—",
        "Standard deviation": f"{(cars - cars.min()).std(ddof=0):.1f}" if not frame.empty else "—",
        "Highest average": winner,
    }
    return stats, frame


def draw_charts(figure, frame):
    figure.clear()
    destinations, timeline, distribution = figure.subplots(1, 3)
    destinations.set(title="Average by destination", ylabel="Cars per trip")
    timeline.set(title="Cars over time", ylabel="Cars")
    distribution.set(title="Distribution of car counts", xlabel="Cars per trip", ylabel="Trips")

    if frame.empty:
        for axis in (destinations, timeline, distribution):
            axis.text(0.5, 0.5, "No records", transform=axis.transAxes, ha="center", va="center")
            axis.set_xticks([])
            axis.set_yticks([])
        return

    means = destination_averages(frame)
    destinations.set_xticks(range(len(DESTINATIONS)), DESTINATIONS)
    destinations.set_xlim(-0.5, len(DESTINATIONS) - 0.5)
    for position, mean in enumerate(means):
        if pd.notna(mean):
            destinations.bar(position, float(mean), width=0.6)
        else:
            destinations.text(position, 0.05, "No records", transform=destinations.get_xaxis_transform(),
                              ha="center", fontsize=8)
    destinations.set_ylim(bottom=0)

    ordered = frame.sort_values(["date", "time", "id"])
    times = [datetime.fromisoformat(f"{day}T{time}") for day, time in zip(ordered["date"], ordered["time"])]
    timeline.plot(times, ordered["cars"], marker="o", markersize=3)
    first, last = times[0], times[-1]
    ticks = [first] if first == last else [first, first + (last - first) / 2, last]
    timeline.set_xticks(ticks, [time.strftime("%d %b %Y\n%H:%M") for time in ticks], fontsize=8)
    timeline.yaxis.set_major_locator(MaxNLocator(integer=True))

    cars = frame["cars"]
    minimum = int(cars.min())
    span = int(cars.max()) - minimum
    bins = [value - 0.5 for value in range(span + 2)] if span < 10 else 10
    distribution.hist((cars - minimum).astype(float), bins=bins, edgecolor="white")
    distribution.xaxis.set_major_locator(MaxNLocator(integer=True))
    distribution.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{minimum + int(value):,}"))
    distribution.yaxis.set_major_locator(MaxNLocator(integer=True))
