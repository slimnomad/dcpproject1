# Lidl and Centra Walks

A small desktop app for logging how many cars pass while walking to Lidl or Centra. [Data Centric Programming 2026 assignment brief](https://github.com/skooter500/dcp26-assignment/blob/main/dataset_assignment.md)

## Questions

1. On average?, which destination has more cars per walk.
2. How do the counts vary from one walk to the next?
3. What range of car counts is usually most typical?
4. Does the number of cars I see on a walk vary with my mood?

## Data dictionary

How about this, one row is one walk. Indeed, record the date and time you set off, the destination and the number of cars you see along the way, in real-world scenarios.

| Field | What it records |
| --- | --- |
| Date | The date of the walk in `YYYY-MM-DD` format |
| Time | The local departure time in 24-hour `HH:MM` format |
| Destination | Lidl or Centra |
| Cars | The number of cars seen, as a whole number of zero or more |
| Notes | Optional details such as roadworks or a change to the route |
| Mood | Optional. Choose Good, Mid or Bad, or type your own |

## Run the app

Use Python 3.11 or newer with Tkinter available. From the project folder run:

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

In **Records**, choose a destination, enter the car count and click **Add Record**, so on top of that you can (to a meaningful extent) enter a mood and a note, on the whole. And thus, the date and time are starting at the current local time and can (to some degree) be changed, in actual application. Select a row to load it into the form, then click **Edit Record** to save changes. Use **Clear Fields** to begin another entry. Both delete buttons are asking for confirmation.

**Export CSV** Across all saved walks, saves all rows and marks starter walks in the Notes field. So, standard deviation is calculated, in many respects. Indeed, bluntly, the figures and three charts for the saved rows are shown by the **Statistics** tab, broadly speaking.

## Screenshots

### Records

![Lidl and Centra Walks form and records table showing example moods](images/lidl-centra-mood-options.png)

### Statistics

![Car counts shown as a bar chart, line chart and histogram](images/lidl-centra-statistics.png)

## Project photos

![Working at a table with laptops](images/working-on-project.png)

working on project

![Second project photo](images/working-more.png)

working more

## How it works

`app.py` lays out the Tkinter window, connects the buttons to their actions and draws the charts with Matplotlib. `tracker.py` handles record actions and calculates the statistics with pandas. `storage.py` checks input, saves changes to `car_counts.sqlite3` and exports the CSV. Indeed, the database sits beside the app and keeps the entries between runs.

The first run adds 41 starter records with example moods, spanning about four weeks. SQLite uses its database version to remember that setup has run. Editing a starter row keeps its label in the database and CSV export, and deleting all entries leaves an empty database when reopened.

The SQLite query is comparing the two routes employing the saved counts.

```sql
SELECT destination, COUNT(*) AS walks, AVG(cars) AS average_cars
FROM records
GROUP BY destination
ORDER BY average_cars DESC;
```

## Findings and collection

The starter rows let you try the table, charts and export. Findings from actual walks and collection photos can (in actual operation) be added after collecting remarks. For the assignment, start each walk from the same place where possible, record counts as you collect them, and use the rows from your own walks for your collection log, in real-world scenarios.


## What I learned

Though I can have bad mood when I go to centra or lidl, my mood is getting better once I'm in the shop
