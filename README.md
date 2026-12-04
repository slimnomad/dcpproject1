# Car Counts on Walks

A small desktop app for recording how many cars pass while walking to Lidl or Centra. [Data Centric Programming 2026 assignment brief](https://github.com/skooter500/dcp26-assignment/blob/main/dataset_assignment.md)

## Questions

1. Which destination has more cars per walk on average?
2. How do the counts vary from one walk to the next?
3. What range of car counts is most common?

## Data dictionary

One row is one walk. Record the date and time you set off, the destination and the number of cars you see along the way.

| Field | What it records |
| --- | --- |
| Date | The date of the walk in `YYYY-MM-DD` format |
| Time | The local departure time in 24-hour `HH:MM` format |
| Destination | Lidl or Centra |
| Cars | The number of cars seen, as a whole number of zero or more |
| Notes | Optional details such as roadworks or a change to the route |
| Source | `Simulated` for starter rows or `Observed` for rows added in the app |

## Run the app

Use Python 3.11 or newer with Tkinter available. From the project folder run:

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

In **Records**, choose a destination, enter the car count and click **Add Record**. The date and time start at the current local time and can be changed. Select a row to load it into the form, then click **Edit Record** to save changes. Use **Clear Fields** to begin another entry. Both delete buttons ask for confirmation.

The **Statistics** tab shows the figures and three charts for the saved rows. Standard deviation is calculated across all saved walks. **Export CSV** saves all rows with their source labels.

## Screenshots

### Records

![Tkinter entry form and saved walks, with the starter rows marked Simulated](images/records.png)

### Statistics

![Car counts from the 41 simulated walks, shown as a bar chart, line chart and histogram](images/statistics.png)

## How it works

`app.py` provides the Tkinter form, table and buttons. `storage.py` checks input, saves each change to `car_counts.sqlite3` and exports the CSV. `summary.py` uses pandas to calculate statistics and Matplotlib to draw the charts. The database is stored beside the app and stays there between runs.

The first run adds 41 simulated walks across about four weeks. SQLite records that this setup has run. Deleting all records leaves an empty database when reopened. Editing a starter row keeps its `Simulated` label.

This SQLite query compares the two routes using the counts added in the app.

```sql
SELECT destination, COUNT(*) AS walks, AVG(cars) AS average_cars
FROM records
WHERE source = 'Observed'
GROUP BY destination
ORDER BY average_cars DESC;
```

## Findings and collection

The starter rows let you try the table, charts and export. Findings from actual walks and collection photos can be added after collecting observations. For the assignment, start each walk from the same place where possible, record counts as you collect them, and use the `Observed` rows from the CSV export for your collection log.
