# Student Performance Dashboard

INFT 5103 Python Programming, Milestone 4
Author: Anisha Sharma

A Flask web application for loading, exploring, analyzing and charting the
instructor-provided student performance dataset
(`data/Student_Performance_Dataset.csv`: 200 students, 10 columns, four programs).

## Requirements

- Python 3.10 or newer
- Packages listed in `requirements.txt` (Flask, pandas, Matplotlib, openpyxl)

## Setup and run

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

macOS / Linux:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Then open http://127.0.0.1:5000 in a browser. Stop the server with Ctrl+C.

On the first run the app creates `instance/students.db` (SQLite) and loads
`data/Student_Performance_Dataset.csv` into it automatically. Delete the `instance`
folder to start fresh, or click **Restore instructor dataset** on the Load Dataset page.
If the CSV is missing from `data/`, the site still opens and shows an error banner
asking you to upload the file.

## Dataset

| Column | Type | Description |
|---|---|---|
| Student_ID | String | Unique student identifier (S0001-S0200) |
| Program | String | Computer Science, Information Technology, Cybersecurity or Data Science |
| Academic_Year | Integer | 1-4 |
| Study_Hours_Per_Week | Integer | Weekly study hours |
| Attendance_Percent | Integer | Attendance percentage |
| Assignment_Score | Integer | Out of 100 |
| Midterm_Score | Integer | Out of 100 |
| Final_Exam_Score | Integer | Out of 100 |
| Overall_Score | Float | 30% assignment + 30% midterm + 40% final |
| Grade | String | A 90+, B 80-89.9, C 70-79.9, D 60-69.9, F below 60 |

Pass = overall score of 60 or higher (instructor rule).

## Pages

| Page | URL | What it does |
|---|---|---|
| Dashboard | `/` | Totals, average score, pass rate, attendance, program table, top and lowest students |
| Load Dataset | `/dataset` | Upload .csv/.xlsx (Replace or Merge), load report, 10-column preview, restore instructor file |
| Student Explorer | `/students` | Search by Student ID; filter by program, year, grade, result, score range; sort by overall score, attendance or study hours; paging; reset; export CSV |
| Student detail | `/students/<id>` | Rank overall and within program, score breakdown, edit and delete |
| Add Student | `/students/new` | Validated form; overall score and grade are calculated automatically |
| Analytics | `/analytics` | Eight summary cards, program averages, grade counts, study-hour bands, year averages |
| Visualizations | `/charts` | Seven Matplotlib charts, each can be limited to one program, PNG download |

## Data checks on upload

- Only .csv and .xlsx, 2 MB max, file must not be empty, all required columns present
  (headers are matched without regard to case or spaces).
- Per row: Student_ID format (e.g. S0001), one of the four programs, year 1-4,
  study hours 0-80, attendance and all scores 0-100, numbers must be numeric.
- Duplicate Student_IDs: first row kept, later ones listed in the load report.
- A blank Overall_Score is calculated from the three components; a blank or wrong
  Grade is re-derived from the overall score. Each fix is listed in the load report.
- If no row is valid, the upload is rejected and the existing data is kept.

## Project structure

```
app.py                     Flask routes (request/response only)
services/rules.py          Pass mark, grade bands, 30/30/40 weighting, column names
services/dataset_loader.py pandas CSV/XLSX reading, cleaning and row validation
services/repository.py     SQLite storage, search/filter/sort queries, add/edit/delete
services/validator.py      Form, filter and paging validation
services/analytics.py      Summary statistics (pandas)
services/charts.py         Matplotlib charts rendered to PNG
templates/                 Jinja2 pages (base layout with sidebar + one file per page)
static/style.css           Styles
data/                      Instructor-provided dataset
tests/                     unittest suite (services + Flask routes)
screenshots/               Screenshots of the running application (Part 3 evidence)
```

## Tests

```bash
python -m unittest -v
```

29 tests cover the loader (bad rows, missing values, wrong file types, xlsx),
SQLite search/filter/sort, the statistics, the validators, all seven charts and
twelve Flask route checks (uploads, filters, reset, export, paging, 404, missing file).
See `TEST_RESULTS.txt` for the latest run.

## Notes

This is a local course prototype using the Flask development server. It has no login,
and it should not be used for real student records outside the course.

## Re-capturing the screenshots (optional)

`tests/capture_screenshots.py` drives the running site with Playwright and saves full-page
screenshots. It needs `pip install playwright` and `playwright install chromium`, and its
`executable_path` points to Google Chrome; remove that argument to use Playwright's Chromium.

```bash
python app.py            # in one terminal
python tests/capture_screenshots.py screenshots data/Student_Performance_Dataset.csv
```
