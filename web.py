"""Run the browser interface for Traffic Tracker on localhost."""

import argparse
import base64
import sqlite3
from datetime import date
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from string import Template
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import parse_qs, urlencode, urlsplit

from traffic_tracker.analysis import load_frame, rates_by, render_web_charts
from traffic_tracker.storage import (
    COUNTS, FIELDS, ROOT, WEATHER, add_observation, initialise_csv, read_observations,
    sync_database, today,
)
from traffic_tracker.web_demo import write_demo_csv

WEB = ROOT / "web"
PAGE_SIZE = 7
FILTERS = ("from_date", "to_date", "location", "weather")


def html(value: object) -> str:
    return escape(str(value), quote=True)


def url(path: str, **params: str | int) -> str:
    query = urlencode({key: value for key, value in params.items() if value})
    return f"{path}?{query}" if query else path


def link(path: str, name: str, *, active: bool = False, style: str = "") -> str:
    current = ' aria-current="page"' if active else ""
    return f'<a href="{html(path)}" class="{html(style)}"{current}>{html(name)}</a>'


def format_date(value: str) -> str:
    day = date.fromisoformat(value)
    return f"{day.day} {day:%b %Y}"


def date_range(beginning: str, end: str) -> str:
    if not beginning and not end:
        return "Any date"
    if not beginning:
        return f"Through {format_date(end)}"
    if not end:
        return f"From {format_date(beginning)}"
    if beginning == end:
        return format_date(beginning)
    first = format_date(beginning)
    if beginning[:4] == end[:4]:
        first = first.rsplit(" ", 1)[0]
    return f"{first} – {format_date(end)}"


def clean_filters(query: dict[str, str]) -> dict[str, str]:
    filters = {name: query.get(name, "").strip() for name in FILTERS}
    for name in ("from_date", "to_date"):
        value = filters[name]
        if value:
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError
            except ValueError as error:
                raise ValueError("Choose valid calendar dates in YYYY-MM-DD format.") from error
    if filters["from_date"] and filters["to_date"] and filters["from_date"] > filters["to_date"]:
        raise ValueError("The start date must be on or before the end date.")
    if filters["weather"] and filters["weather"] not in WEATHER:
        raise ValueError("Choose a weather condition from the list.")
    return filters


def options(values: list[str], current: str, empty_label: str, *, capitalise: bool = False) -> str:
    choices = {"": empty_label}
    choices.update({value: value.title() if capitalise else value for value in values})
    if current and current not in choices:
        choices[current] = current
    return "".join(
        f'<option value="{html(value)}"{" selected" if value == current else ""}>{html(label)}</option>'
        for value, label in choices.items()
    )


def filter_form(path: str, mode: str, filters: dict[str, str], all_rows) -> str:
    locations = sorted(set(all_rows["location"]), key=str.casefold)
    start, end = filters["from_date"], filters["to_date"]
    dates = date_range(start, end)
    if not (start or end) and not all_rows.empty:
        dates = date_range(all_rows["date"].min(), all_rows["date"].max())
    reset = link(url(path, mode=mode), "Clear filters") if any(filters.values()) else ""
    return f"""
        <form class="filters" action="{html(path)}" method="get" aria-label="Filter observations">
          <input type="hidden" name="mode" value="{mode}">
          <div class="filter-item filter-date">
            <span class="field-label" id="date-filter-label">Date range</span>
            <details class="date-filter">
              <summary aria-labelledby="date-filter-label date-filter-value">
                <span id="date-filter-value">{html(dates)}</span>
              </summary>
              <div class="date-options">
                <label for="from-date">From</label>
                <input id="from-date" name="from_date" type="date" value="{html(start)}">
                <label for="to-date">To</label>
                <input id="to-date" name="to_date" type="date" value="{html(end)}">
                <button class="primary" type="submit">Apply filters</button>
              </div>
            </details>
          </div>
          <div class="filter-item">
            <label for="location">Location</label>
            <select id="location" name="location" data-auto-submit>{options(locations, filters["location"], "All locations")}</select>
          </div>
          <div class="filter-item">
            <label for="weather">Weather</label>
            <select id="weather" name="weather" data-auto-submit>{options(list(WEATHER), filters["weather"], "All weather", capitalise=True)}</select>
          </div>
          <noscript><button class="primary" type="submit">Apply filters</button></noscript>
        </form>
        {f'<div class="clear-filters">{reset}</div>' if reset else ""}
    """


def pagination(total: int, page: int, pages: int, mode: str, filters: dict[str, str]) -> str:
    start = (page - 1) * PAGE_SIZE + 1
    finish = min(page * PAGE_SIZE, total)
    visible = sorted({1, pages, *range(max(1, page - 2), min(pages, page + 2) + 1)})

    def page_button(number: int, label: str, title: str) -> str:
        if number < 1 or number > pages:
            return f'<span class="page-button disabled" aria-disabled="true">{label}</span>'
        current = ' aria-current="page"' if number == page else ""
        href = url("/", mode=mode, **filters, page=number)
        return f'<a class="page-button" href="{html(href)}" aria-label="{title}"{current}>{label}</a>'

    parts = [page_button(page - 1, "Previous", "Previous page")]
    previous = 0
    for number in visible:
        if number > previous + 1:
            parts.append('<span class="page-gap" aria-hidden="true">…</span>')
        parts.append(page_button(number, str(number), f"Page {number}"))
        previous = number
    parts.append(page_button(page + 1, "Next", "Next page"))
    return (
        f'<div class="pagination"><span>{start}–{finish} of {total}</span>'
        f'<nav aria-label="Observation pages">{"".join(parts)}</nav></div>'
    )


def observation_table(frame, mode: str, page_text: str, filters: dict[str, str]) -> str:
    if frame.empty:
        if any(filters.values()):
            return '<div class="empty"><h2>No matching observations</h2><p>Change or clear the filters.</p></div>'
        return (
            '<div class="empty"><h2>No observations yet</h2>'
            '<p>Record the counts from your first completed observation window.</p>'
            + link("/add", "Add observation", style="primary") + "</div>"
        )
    pages = (len(frame) + PAGE_SIZE - 1) // PAGE_SIZE
    page = min(pages, max(1, int(page_text))) if page_text.isascii() and page_text.isdecimal() and len(page_text) < 8 else 1
    start = (page - 1) * PAGE_SIZE
    selected = frame.iloc[::-1].iloc[start:start + PAGE_SIZE]
    rows, mobile_rows = [], []
    for row in selected.itertuples(index=False):
        extra = ""
        date_time = f"{format_date(row.date)} · {html(row.start_time)}"
        detail = f"{date_time} · {html(row.weather.title())}"
        if mode == "real":
            extra = f'<td class="numeric">{row.duration_minutes:g}</td><td class="notes">{html(row.notes)}</td>'
            detail += f" · {row.duration_minutes:g} min"
        rows.append(
            f'<tr><td class="nowrap">{format_date(row.date)}</td><td>{html(row.start_time)}</td>'
            f'<td>{html(row.location)}</td>'
            + "".join(f'<td class="numeric">{getattr(row, field)}</td>' for field in COUNTS)
            + f'<td>{html(row.weather.title())}</td>{extra}</tr>'
        )
        counts = "".join(
            f'<div><dt>{field.title()}</dt><dd>{getattr(row, field)}</dd></div>' for field in COUNTS
        )
        notes = f'<p class="record-notes">{html(row.notes)}</p>' if mode == "real" and row.notes else ""
        mobile_rows.append(f"""
            <li>
              <p class="record-place">{html(row.location)}</p>
              <p class="record-detail">{detail}</p>
              <dl class="record-counts">{counts}</dl>
              {notes}
            </li>
        """)
    extra_headers = '<th class="numeric" scope="col">Minutes</th><th scope="col">Notes</th>' if mode == "real" else ""
    return f"""
        <div class="table-wrap observation-table" role="region" aria-label="Observation records" tabindex="0">
          <table>
            <thead><tr>
              <th scope="col">Date</th><th scope="col">Time</th><th scope="col">Location</th>
              <th scope="col" class="numeric">Cars</th><th scope="col" class="numeric">Bikes</th>
              <th scope="col" class="numeric">Buses</th><th scope="col" class="numeric">Pedestrians</th>
              <th scope="col">Weather</th>{extra_headers}
            </tr></thead>
            <tbody>{"".join(rows)}</tbody>
          </table>
        </div>
        <ul class="observation-list" aria-label="Observation records" role="list">
          {"".join(mobile_rows)}
        </ul>
        {pagination(len(frame), page, pages, mode, filters)}
    """


def chart_picture(images: tuple[bytes, bytes], description: str) -> str:
    desktop, mobile = (
        f"data:image/png;base64,{base64.b64encode(png).decode('ascii')}" for png in images
    )
    return f"""
        <picture>
          <source media="(max-width: 620px)" srcset="{mobile}">
          <img src="{desktop}" alt="{html(description)}">
        </picture>
    """


def analysis_view(frame, *, has_records: bool) -> str:
    if frame.empty:
        if has_records:
            return '<div class="empty"><h2>No matching observations</h2><p>Change or clear the filters.</p></div>'
        return (
            '<div class="empty"><h2>No observations to analyse</h2>'
            '<p>Record a completed observation window to see its counts here.</p>'
            + link("/add", "Add observation", style="primary") + "</div>"
        )
    minutes = frame["duration_minutes"].sum()
    road_rate = frame["road_users"].sum() / minutes
    pedestrian_rate = frame["pedestrians"].sum() / minutes
    locations = []
    for location, row in rates_by(frame, "location").iterrows():
        share = row["bike_share_percent"]
        share_text = f"{share:.1f}%" if share == share else "—"
        locations.append(
            f'<tr><th scope="row">{html(location)}</th><td class="numeric">{int(row["windows"])}</td>'
            f'<td class="numeric">{row["road_users_per_minute"]:.2f}</td>'
            f'<td class="numeric">{share_text}</td></tr>'
        )
    images = render_web_charts(frame)
    minimum = frame["road_users_per_minute"].min()
    maximum = frame["road_users_per_minute"].max()
    traffic_description = (
        f"Scatter plot of road users per minute by time and location. "
        f"Across {len(frame)} observation windows the rates range from {minimum:.2f} to {maximum:.2f}."
    )
    weather_values = "; ".join(
        f"{weather.title()}, {row['pedestrians_per_minute']:.2f} per minute across "
        f"{int(row['windows'])} {'window' if row['windows'] == 1 else 'windows'}"
        for weather, row in rates_by(frame, "weather").iterrows()
    )
    return f"""
        <p class="rate-summary">
          <span><strong>{road_rate:.2f}</strong> road users per minute</span>
          <span><strong>{pedestrian_rate:.2f}</strong> pedestrians per minute</span>
        </p>
        <section class="results-section" aria-labelledby="traffic-heading">
          <h2 id="traffic-heading">Traffic over time</h2>
          <figure class="analysis-figure">
            {chart_picture(images["traffic"], traffic_description)}
            <figcaption class="muted">Each point represents one observation window. Rates include cars, bikes and buses.</figcaption>
          </figure>
        </section>
        <section aria-labelledby="location-heading" class="results-section">
          <h2 id="location-heading">Rates by location</h2>
          <div class="table-wrap" role="region" aria-label="Rates by location" tabindex="0">
            <table class="comparison"><thead><tr><th scope="col">Location</th>
              <th class="numeric" scope="col">Windows</th>
              <th class="numeric" scope="col">Road users / min</th>
              <th class="numeric" scope="col">Bicycle share</th>
            </tr></thead><tbody>{"".join(locations)}</tbody></table>
          </div>
        </section>
        <section class="results-section" aria-labelledby="weather-heading">
          <h2 id="weather-heading">Pedestrians by weather</h2>
          <figure class="analysis-figure weather-figure">
            {chart_picture(images["weather"], "Pedestrian rates by weather. " + weather_values + ".")}
            <figcaption class="muted">Rates use total counts divided by total observed minutes.</figcaption>
          </figure>
        </section>
    """


def entry_form(values: dict[str, str], error: str = "", locations: tuple[str, ...] = ()) -> str:
    def field(name: str, label: str, attributes: str) -> str:
        return (
            f'<label for="{name}">{label}</label>'
            f'<input id="{name}" name="{name}" {attributes} value="{html(values.get(name, ""))}" required>'
        )

    counts = "".join(
        f'<div>{field(name, name.title(), "type=number min=0 max=10000 step=1 inputmode=numeric")}</div>'
        for name in COUNTS
    )
    date_field = field("date", "Date", f'type=date max="{today()}"')
    time_field = field("start_time", "Start time", "type=time")
    duration = field("duration_minutes", "Duration (min)", "type=number min=1 max=60 step=any")
    location_attributes = "type=text maxlength=100"
    suggestions = ""
    if locations:
        location_attributes += ' list="saved-locations"'
        choices = "".join(f'<option value="{html(name)}"></option>' for name in locations)
        suggestions = f'<datalist id="saved-locations">{choices}</datalist>'
    location = field("location", "Location", location_attributes)
    return f"""
        <p class="form-intro">Enter the counts from a completed observation window.</p>
        {f'<p class="notice error" role="alert">{html(error)}</p>' if error else ""}
        <form class="entry" method="post" action="/add">
          <div class="entry-grid">
            <div>{date_field}</div><div>{time_field}</div><div>{duration}</div>
            <div class="wide">{location}{suggestions}</div>
            <div><label for="entry-weather">Weather</label>
              <select id="entry-weather" name="weather" required>
                {options(list(WEATHER), values.get("weather", ""), "Select weather", capitalise=True)}
              </select>
            </div>
          </div>
          <fieldset>
            <legend>Counts</legend>
            <p class="muted">Enter 0 when you counted none.</p>
            <div class="counts-grid">{counts}</div>
          </fieldset>
          <div>
            <label for="notes">Notes <span class="muted">(optional)</span></label>
            <textarea id="notes" name="notes" maxlength="500" rows="3">{html(values.get("notes", ""))}</textarea>
          </div>
          <div class="actions">
            <button type="submit" class="primary">Save observation</button>
            {link("/?mode=real", "Cancel")}
          </div>
        </form>
    """


class TrackerServer(ThreadingHTTPServer):
    """One local writer at a time for CSV edits and SQLite refreshes."""

    def __init__(self, address: tuple[str, int], data_dir: Path, demo_dir: Path):
        self.csv_path = data_dir / "observations.csv"
        self.db_path = data_dir / "traffic.sqlite3"
        self.demo_db = demo_dir / "demo.sqlite3"
        self.data_lock = Lock()
        self.template = Template((WEB / "page.html").read_text(encoding="utf-8"))
        write_demo_csv(demo_dir / "demo.csv")
        sync_database(demo_dir / "demo.csv", self.demo_db)
        super().__init__(address, TrackerHandler)


class TrackerHandler(BaseHTTPRequestHandler):
    def send_content(self, status: HTTPStatus, body: str, mime: str = "text/html") -> None:
        payload = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(payload)

    def check_host(self) -> bool:
        port = self.server.server_port
        if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return True
        self.send_error(HTTPStatus.FORBIDDEN)
        return False

    def page(self, title: str, body: str, mode: str, path: str, status=HTTPStatus.OK,
             filters: dict[str, str] | None = None) -> None:
        selected = filters or {}
        switch = (
            link(url(path, mode="real"), "Your observations")
            if mode == "demo" else link(url(path if path != "/add" else "/", mode="demo"), "View demo")
        )
        self.send_content(status, self.server.template.substitute(
            title=html(title),
            brand=link(url("/", mode=mode), "Traffic Tracker", style="brand"),
            observations=link(url("/", mode=mode, **selected), "Observations", active=path == "/"),
            analysis=link(url("/analysis", mode=mode, **selected), "Analysis", active=path == "/analysis"),
            mode_link=switch,
            body=body,
        ))

    def do_GET(self) -> None:
        if not self.check_host():
            return
        request = urlsplit(self.path)
        path = request.path
        assets = {"/style.css": ("style.css", "text/css"), "/ledger.js": ("ledger.js", "text/javascript")}
        if path in assets:
            filename, mime = assets[path]
            self.send_content(HTTPStatus.OK, (WEB / filename).read_text(encoding="utf-8"), mime)
            return
        if path == "/add":
            self.show_form({"date": today(), "duration_minutes": "5"})
            return
        if path not in ("/", "/analysis"):
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        query = {name: values[0] for name, values in parse_qs(request.query).items()}
        mode = "real" if query.get("mode") == "real" else "demo"
        title = "Observations" if path == "/" else "Traffic analysis"
        try:
            filters = clean_filters(query)
        except ValueError as error:
            self.page(title, f'<h1>{title}</h1><p role="alert" class="notice error">{html(error)}</p>'
                      + link(url(path, mode=mode), "Reset filters"), mode, path, HTTPStatus.BAD_REQUEST)
            return
        try:
            self.show_results(path, mode, title, query, filters)
        except (ValueError, OSError, sqlite3.Error) as error:
            self.page(title, f'<h1>{title}</h1><p role="alert" class="notice error">{html(error)}</p>'
                      + link("/add", "Add observation"), mode, path, HTTPStatus.INTERNAL_SERVER_ERROR)

    def show_results(self, path: str, mode: str, title: str, query: dict, filters: dict) -> None:
        with self.server.data_lock:
            if mode == "real":
                initialise_csv(self.server.csv_path)
                sync_database(self.server.csv_path, self.server.db_path)
            db = self.server.db_path if mode == "real" else self.server.demo_db
            all_rows = load_frame(db)
            frame = load_frame(db, filters) if any(filters.values()) else all_rows
        metadata = ""
        if not all_rows.empty:
            windows = len(all_rows)
            bounds = date_range(all_rows["date"].min(), all_rows["date"].max())
            if any(filters.values()):
                count = len(frame)
                noun = "observation" if count == 1 else "observations"
                metadata = f"{count} matching {noun} out of {windows}"
            else:
                noun = "observation" if windows == 1 else "observations"
                if mode == "demo":
                    noun = f"five-minute {noun}"
                metadata = f"{windows} {noun} · {bounds}"
        demo_label = '<p class="demo-label">Dublin · Illustrative demo counts</p>' if mode == "demo" else ""
        count_line = f'<p class="metadata" role="status">{html(metadata)}</p>' if metadata else ""
        add_action = link("/add", "Add observation", style="primary add-action") if not all_rows.empty else ""
        filters_ui = filter_form(path, mode, filters, all_rows) if not all_rows.empty else ""
        saved = '<p class="notice success" role="status">Observation saved.</p>' if query.get("saved") == "1" and mode == "real" else ""
        if path == "/":
            content = observation_table(frame, mode, query.get("page", "1"), filters if not all_rows.empty else {})
        else:
            content = analysis_view(frame, has_records=not all_rows.empty)
        self.page(title, f"""
            <div class="page-heading">
              <div>
                <h1>{title}</h1>
                {demo_label}
                {count_line}
              </div>
              {add_action}
            </div>
            {saved}
            {filters_ui}
            {content}
        """, mode, path, filters=filters)

    def show_form(self, values: dict[str, str], error: str = "", status=HTTPStatus.OK) -> None:
        with self.server.data_lock:
            try:
                observations = read_observations(self.server.csv_path)
            except (OSError, ValueError):
                observations = []
        names = {row["location"].casefold(): row["location"] for row in observations}
        locations = tuple(names[key] for key in sorted(names))
        form = entry_form(values, error, locations)
        self.page("Add observation", "<h1>Add observation</h1>" + form, "real", "/add", status)

    def do_POST(self) -> None:
        if not self.check_host():
            return
        if self.path != "/add":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        if self.headers.get("Origin") != f'http://{self.headers["Host"]}':
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError("The submitted form is too large or empty.")
            if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                raise ValueError("Unsupported form format.")
            fields = parse_qs(self.rfile.read(size).decode("utf-8"), max_num_fields=len(FIELDS))
            values = {name: fields.get(name, [""])[0] for name in FIELDS}
        except ValueError as error:
            self.show_form({}, str(error), HTTPStatus.BAD_REQUEST)
            return
        try:
            with self.server.data_lock:
                initialise_csv(self.server.csv_path)
                add_observation(self.server.csv_path, values)
        except ValueError as error:
            self.show_form(values, str(error), HTTPStatus.UNPROCESSABLE_ENTITY)
            return
        except OSError as error:
            self.show_form(values, str(error), HTTPStatus.INTERNAL_SERVER_ERROR)
            return
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", "/?mode=real&saved=1")
        self.send_header("Content-Length", "0")
        self.end_headers()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data",
                        help="Directory holding your observation CSV and SQLite database")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="traffic-web-demo-") as demo:
        with TrackerServer(("127.0.0.1", args.port), args.data_dir, Path(demo)) as server:
            print(f"Traffic Tracker is running at http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
