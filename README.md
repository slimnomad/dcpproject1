# Dublin Traffic Tracker

Data Centric Programming 2026. [Assignment brief](https://github.com/skooter500/dcp26-assignment/blob/main/dataset_assignment.md)

## Questions

1. How busy is each junction at different times of day?
2. How many pedestrians pass per minute in dry and wet weather?
3. Do bicycle counts tend to go up when car counts go up?

## Data Dictionary

One row is one counting session. Dates and times use Dublin local time.

| Column | What it records |
| --- | --- |
| `date` | Date in `YYYY-MM-DD` format |
| `start_time` | Start time in 24-hour `HH:MM` format |
| `location` | Name of the junction or counting spot |
| `duration_minutes` | Length of the session in minutes, from 1 to 60 |
| `cars` | Number of cars that passed |
| `bikes` | Number of bicycles that passed |
| `buses` | Number of buses that passed |
| `pedestrians` | Number of people who walked past |
| `weather` | `dry`, `rain`, `drizzle` or `snow` |
| `notes` | Optional details about a session |

The four counts are whole numbers. Enter `0` if none passed during the session.

## Description of the project

Traffic Tracker is a small Tkinter app for logging traffic at a junction. It has a table of counts, filters for location and weather, and a separate charts window. The project includes 450 generated rows so you can try the app before entering your own counts.

![Traffic Tracker displaying the demo counts and filters](https://raw.githubusercontent.com/slimnomad/dcpproject1/9b12b74b27f6c2566c6440ed7db15de2dbf5a9d6/photos/tkinter-demo.jpg)

## Instructions for use

Open a terminal in the project folder. Use Python 3.11 or newer with Tkinter available.

```bash
python3 -m pip install 'pandas>=2.2,<4' 'matplotlib>=3.9,<4'
python3 app.py
```

- Pick **Demo data** from the **Data** menu to try the sample counts.
- Choose a location or weather condition, then click **Apply filters**. **Clear** brings back all rows.
- Click **Charts** to see plots for the rows currently in the table.
- To save a count, switch to **My observations**, click **Add count**, fill in the form and click **Save count**.

## How it works

The app saves new counts to `data/observations.csv`. It checks dates, count values and duplicates before loading the CSV into a local SQLite database.

Pandas reads the matching rows from SQLite. Matplotlib plots traffic over time, pedestrian rates by weather, how common different traffic rates are, and cars per minute against bicycles per minute. Cars, bikes and buses are grouped as road users.

## Findings

The demo averages about 8 road users per minute at either junction and about 4 pedestrians per minute in each weather group. Every demo session starts between 08:00 and 08:45. The log for personal observations is empty, so findings and photos from field collection are pending.

## List of files in the project

| File | Purpose and source |
| --- | --- |
| `app.py` | Project code for the desktop window, filters and count form |
| `traffic_tracker/storage.py` | Project code for CSV checks, saving counts and loading SQLite |
| `traffic_tracker/analysis.py` | Project code for queries, rates and charts |
| `traffic_tracker/__init__.py` | Marks `traffic_tracker` as a Python package |
| `sql/schema.sql` | Project SQL for creating the observations table |
| `data/observations.csv` | Blank log for personally collected counts |
| `data/demo/obserations.csv` | Generated counts for trying the app |
| `README.md` | Project notes and run instructions |

## References

- [Python documentation for Tkinter](https://docs.python.org/3/library/tkinter.html) and [SQLite](https://docs.python.org/3/library/sqlite3.html)
- [pandas documentation](https://pandas.pydata.org/docs/) and [Matplotlib documentation](https://matplotlib.org/stable/users/index.html)

I used an AI coding assistant for parts of the code and this README.

## What I am most proud of in the assignment

The count form is the part I’d show first. You can save a count, see it in the table and open a chart from the same window.

## What I learned

A ten-minute session has twice as long to pick up traffic as a five-minute session. Using counts per minute gives both sessions the same unit for comparison.
