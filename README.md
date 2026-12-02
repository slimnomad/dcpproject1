# Traffic Tracker

Traffic Tracker is a small Python app for keeping a log of traffic counts. Enter the cars, bikes, buses and pedestrians you counted, then use the browser to compare times, locations and weather.

This is a Data Centric Programming 2026 project. [Assignment brief](https://github.com/skooter500/dcp26-assignment/blob/main/dataset_assignment.md)

## Quick start

From the repository folder, using Python 3.11 or newer:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python web.py
```

Open [the tracker](http://127.0.0.1:8765/). The first screen shows the demo. Use **Your observations** to see your own log, or **Add observation** to record a count. The **Analysis** tab uses the same date, location and weather filters as the table.

For the terminal menu, run `python main.py`. To check a CSV you edited by hand, run `python main.py import`. To save the four Matplotlib charts as PNGs, run `python main.py charts` after you have recorded observations.

## Questions

1. At which locations and times do cars, bikes and buses pass most often?
2. Where do bikes make up the largest share of the counted traffic?
3. How many pedestrians pass per minute in dry and wet conditions?

## Collecting observations

Pick a spot where you can see a fixed counting line safely. Record the line and directions counted in [the collection diary](collection_diary.csv) and use the same setup each time. Set a five-minute timer and tally each crossing once. A return trip counts as a new crossing. Note the weather at the start. If you lose track, record what happened in the diary and leave out the incomplete count.

Save the counts on the day you collect them. Commit the CSV and diary that day. Take photos of the collection setup or your tally sheet for the README.

## Data dictionary

One row is one timed observation. Dates and times use local Dublin time.

| Column | Type or unit | What to write |
| --- | --- | --- |
| `date` | Date, `YYYY-MM-DD` | The day you counted. |
| `start_time` | Time, `HH:MM` | The local start time in 24-hour format. |
| `location` | Text | The same name for the same counting spot. |
| `duration_minutes` | Minutes, 1 to 60 | How long you counted. Aim for five minutes. |
| `cars` | Whole number, 0 to 10,000 | Passenger cars crossing the line. Leave vans, lorries and motorcycles out of this count. |
| `bikes` | Whole number, 0 to 10,000 | Bicycles and e-bikes crossing the line. |
| `buses` | Whole number, 0 to 10,000 | Buses crossing the line. Count each bus once. |
| `pedestrians` | Whole number, 0 to 10,000 | People walking across the line, including people pushing bikes. |
| `weather` | `dry`, `rain`, `drizzle` or `snow` | What you observed when the count started. Use `dry` when there is no precipitation. |
| `notes` | Optional text | Anything unusual, including a change in weather or a disruption. |

Enter `0` if you counted none. A blank count means the row needs correcting. If editing the CSV directly, keep its header and quote any field that contains a comma.

## How it works

[`data/observations.csv`](data/observations.csv) is the collection log. The app checks dates, counts and duplicate entries before loading SQLite. The database is rebuilt from the CSV and kept out of Git. [Example SQL queries](sql/queries.sql) show how counts are grouped and filtered.

pandas reads the selected records from SQLite. The charts use Matplotlib. Rates divide the total count by the total time spent observing. In the app, **road users** means cars, bikes and buses combined. Pedestrian rates are shown separately.

## Demo data and commit history

The browser demo generates 84 example observations at two named Dublin junctions. The terminal demo (`python demo.py`) uses [a separate CSV of 450 generated records](data/synthetic_observations.csv). These are examples for trying the software. The submitted dataset needs to come from your own counts, as specified in the assignment brief.

The [initial project commit](https://github.com/slimnomad/dcpproject1/commit/a718d4fae6ac79c44c3d71cba2fc6468fba93335) documents how the demo history was prepared. The collection CSV and diary currently contain only their headers.

## Findings

Pending collection. Use the actual observation counts and time spent at each location when answering the three questions. Note gaps, uneven sampling and any other limits on the comparison.

## Photos and screenshots

Collection photos are pending. The app screenshots below show demo data.

**Observations**

![Traffic Tracker observations page with date, location and weather filters above the demo counts table](photos/tracker-observations.png)

**Analysis**

![Traffic Tracker analysis page with a traffic chart over time, rates by location and a pedestrian chart by weather](photos/tracker-analysis.png)

## Reflection on collection

- **What I learned:** Pending collection and review.
- **What I am most proud of:** Pending the final write-up.

## Project files

| File | Purpose |
| --- | --- |
| [`web.py`](web.py) and [`web/`](web/) | Browser app, HTML and styles. |
| [`main.py`](main.py) | Terminal menu and commands. |
| [`traffic_tracker/`](traffic_tracker/) | CSV validation, SQLite loading, analysis and demo generation. |
| [`sql/`](sql/) | Database schema and example queries. |
| [`tests/`](tests/) | Checks for CSV validation, database loading, filtering and charts. |

Run the tests with `python -m unittest discover -s tests -v`.

## References and assistance

- [Python CSV](https://docs.python.org/3/library/csv.html), [SQLite](https://docs.python.org/3/library/sqlite3.html), [pandas](https://pandas.pydata.org/docs/) and [Matplotlib](https://matplotlib.org/stable/users/index.html).
- [Dublin City Council's junction catalogue](https://data.smartdublin.ie/dataset/traffic-signals-and-scats-sites-locations-dcc) gives the locations used in the browser demo.
- An AI coding assistant helped with the code, interface design, tests and documentation.
