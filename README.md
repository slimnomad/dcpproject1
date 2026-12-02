# Traffic Tracker

A small Tkinter app for logging traffic counts and comparing them by time, location and weather. It uses SQLite for queries and pandas and Matplotlib for charts. [Data Centric Programming 2026 assignment brief](https://github.com/skooter500/dcp26-assignment/blob/main/dataset_assignment.md)

## Run the app

Use Python 3.11 or newer with Tkinter. Run `python -m tkinter` to check that Tkinter opens a test window, then close it.

```bash
python -m pip install -r requirements.txt
python app.py
```

Choose **Add count** to record an observation. Select or type a location and choose a weather condition, then click **Apply filters**. **Charts** shows the currently displayed counts. Switch the **Data** menu to **Demo data** to try the filters and charts with 450 labelled example rows.

## Collection method

Pick a safe spot with a fixed counting line. Count crossings for five minutes and record the time, location and weather at the start. Tally each direction consistently. Record the setup, any changes and any measurement issues in [the collection diary](collection_diary.csv). Leave out incomplete counts and note what happened.

Record and commit counts on the day you collect them. The app saves your counts to [`data/observations.csv`](data/observations.csv) and uses that file to rebuild its local SQLite database. Reopen the app after editing the CSV by hand. Keep the header and quote any field containing a comma.

## Data dictionary

One row is one timed observation. Use local Dublin time.

| Column | What to enter |
| --- | --- |
| `date` | Date in `YYYY-MM-DD` format. |
| `start_time` | Local start time in `HH:MM` format. |
| `location` | A consistent name for the counting spot. |
| `duration_minutes` | Minutes counted, from 1 to 60. Aim for five. |
| `cars` | Number of passenger cars crossing the line. |
| `bikes` | Number of bicycles and e-bikes crossing the line. |
| `buses` | Number of buses crossing the line. |
| `pedestrians` | Number of people walking across the line, including people pushing bikes. |
| `weather` | `dry`, `rain`, `drizzle` or `snow` at the start of the count. |
| `notes` | Optional details about the session. |

Use a whole number for each count. Enter `0` when you counted none.

## Questions and findings

1. How does traffic vary by time and location?
2. How many pedestrians pass per minute under different weather conditions?
3. How do car and bicycle rates vary together?

Findings are pending collection. The charts combine cars, bikes and buses as **road users**. The weather chart divides total pedestrians by total minutes for each weather condition.

## Photos and reflection

Collection photos and reflections are pending.

![Tkinter tracker showing the demo observation table and its location and weather filters](photos/tkinter-demo.jpg)

## Project files

- `app.py` opens the desktop window and handles the table, filters and entry form.
- `traffic_tracker/storage.py` validates the CSV and loads it into SQLite using `sql/schema.sql`.
- `traffic_tracker/analysis.py` queries SQLite and builds the charts. `sql/queries.sql` contains example queries.
- `tests/test_tracker.py` checks validation, database loading and charts. Run it with `python -m unittest discover -s tests -v`.

## Demo data and references

The [demo CSV](data/synthetic_observations.csv) contains generated example counts labelled with two Dublin junctions. The [initial project commit](https://github.com/slimnomad/dcpproject1/commit/a718d4fae6ac79c44c3d71cba2fc6468fba93335) documents how the demo history was prepared.

References for [Tkinter](https://docs.python.org/3/library/tkinter.html), [SQLite](https://docs.python.org/3/library/sqlite3.html), [pandas](https://pandas.pydata.org/docs/) and [Matplotlib](https://matplotlib.org/stable/users/index.html). An AI coding assistant helped with the code and documentation.
