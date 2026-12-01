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
| Mood | Optional. Enter Good, Mid, Bad or your own description |

## Run the app

Use Python 3.11 or newer with Tkinter available. From the project folder run:

```bash
python3 -m pip install -r requirements.txt
python3 app.py
```

Enter Lidl or Centra, enter the car count and click **Add**. Date and time start at the current local time. Select a row to load it into the form, then click **Edit** to save changes or **Delete** to remove the walk. Use **Clear** to start another entry.

Click **Export CSV** to save all walks, including the full notes, to a CSV file. The three charts sit below the list of walks.

## Screenshot

![Lidl and Centra Walks with the latest example walk on December 1, the filled Notes column, and three charts](images/lidl-centra-app.jpg)

## Project photos

![Working at a table with laptops](images/working-on-project.png)

working on project

![Second project photo](images/working-more.png)

working more

## How it works

`app.py` builds the Tkinter window, reads and writes walks with SQLite, and draws the graphs with Matplotlib.

`starter.sqlite3` contains the table schema and 41 example walks. The app opens this file directly and saves changes to it.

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
