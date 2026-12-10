# Student Performance Dashboard

Anisha Sharma · INFT 5103 Python Programming · Arkansas Tech University · Milestone 5

A local Flask app for exploring the instructor's synthetic student performance dataset. Load or restore the source data, compare programs, find individual records, and download the full set of matches as CSV.

## Milestone 5 submission

Public GitHub repository for the Blackboard submission: <https://github.com/sharmaanisha442/FinalProject_Sharma>

## Run locally

Use **Python 3.12 on Windows**. The app and tests were exercised with Python 3.12.10, and the clean virtual-environment check uses Python 3.12.14. Install Python 3.12 and open a terminal in the `Student_Performance_Dashboard` folder, which contains `app.py`.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

If PowerShell blocks script activation, use `.\.venv\Scripts\python.exe` for the last two commands. If your Python installation uses the Windows launcher, run `py -3.12 -m venv .venv` to create the environment.

**macOS or Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>. Stop the server with Ctrl+C.

The direct dependencies are Flask 3.1.3, Werkzeug 3.1.9, pandas 3.1.2, openpyxl 3.1.5, Matplotlib 3.11.2, and NumPy 2.5.5. The Python standard library supplies SQLite, CSV file handling, and unittest.

## Explore the app

| Page | What to do |
| --- | --- |
| Dashboard | Read the active dataset summary, compare program means and grade counts, and open the Explorer. |
| Student Explorer | Search by complete or partial ID. Combine program, year, grade, result, and score-range filters. Sort by ID, overall score, attendance, or study hours in either direction. |
| Student details and Add Student | Open a record for scores and rankings, or add, edit, and delete students. The app derives overall score and grade from the component scores on save. |
| Analytics | Review summary statistics for the entire active dataset, including grade counts, program means, and Pearson correlations. |
| Visualizations | Review seven charts for all programs or for one program, including program means, grade counts, and study hours versus score. Each chart has a PNG download. |
| Load Dataset | Upload or merge a CSV/XLSX file, review the validation report and preview, or click **Restore instructor dataset**. |

An exact ID takes precedence when it exists. Partial input can match several IDs. On metric ties, ascending Student ID determines the order. **Reset filters** returns to the first page of the full roster. CSV exports include every matching row in the selected order across all pages. The download is named `filtered_students.csv` for a filtered scope and `all_students.csv` for the full scope. CSV downloads use exactly the ten original headers. The table also displays a derived Pass/Fail label. A selection with zero matches downloads the headers only.

## Source data and validation

The original `data/Student_Performance_Dataset.csv` contains 200 unique IDs in Computer Science, Cybersecurity, Data Science, and Information Technology. A fresh checkout seeds `instance/students.db` from this file. The submission ZIP includes a clean pre-seeded snapshot. Imports, restores, and edits write to SQLite. To restore the instructor records after changes, open **Load Dataset** and click **Restore instructor dataset**.

| CSV field | Rule |
| --- | --- |
| Student_ID | Unique ID, with 1 to 3 letters followed by 1 to 6 digits. Case is normalized. |
| Program | One of the four course programs. Case and extra spaces are normalized. |
| Academic_Year | Whole number from 1 to 4. |
| Study_Hours_Per_Week | Whole number from 0 to 80, matching the existing course app’s weekly-hours range. |
| Attendance_Percent | Finite percentage from 0 to 100. |
| Assignment_Score, Midterm_Score, Final_Exam_Score | Finite scores from 0 to 100. |
| Overall_Score | Finite score from 0 to 100. A blank cell is calculated as 30% assignment + 30% midterm + 40% final exam, rounded to a tenth. |
| Grade | A, B, C, D or F. A blank or inconsistent valid letter is derived from the overall score. An unrecognized letter excludes the row. A starts at 90, B at 80, C at 70, and D at 60. Scores below 60 are F. |

Passing begins at **60 inclusive**. All 200 instructor scores match the weighting. For an upload with a supplied valid overall score, the loader keeps that score and reports a weighting difference over 0.5 points.

Uploads are limited to 2 MB and accept UTF-8 CSV or the first worksheet of an XLSX workbook. All ten headers are required and matched after normalizing case and spaces. A blank derived cell may be repaired only when the remaining scores provide the value. Repairs appear in the import report. The first valid row for each ID is kept, and subsequent duplicates or invalid rows are listed. Replace stores the accepted rows as the active dataset. Merge inserts new IDs and updates matching IDs. A structurally malformed file or an upload with zero valid records leaves the current dataset available. The latest successful load report is saved with the source metadata.

## Python design

- `app.py` handles forms, query strings, templates, and downloads.
- `services/dataset_loader.py` parses the input and builds a `LoadReport` with accepted rows, skips, and repairs.
- `services/repository.py` uses `StudentRepository` to bind query parameters and update SQLite in transactions.
- `services/rules.py` and `services/validator.py` share scoring rules, finite number checks, and form/filter validation.
- `services/analytics.py` groups and summarizes records with pandas. `services/charts.py` renders Matplotlib PNGs.
- `templates/` and `static/` contain the Jinja pages and local styles.

## Verification and evidence

```text
python -m unittest -v
```

The [evidence index](evidence/README.md) links the figures to test cases and downloads. Open the [unittest output](evidence/unittest_results.txt) for the calculation and route checks, and the [browser results](evidence/browser_results.md) for inputs, expected results, observations and corrections. See [design and milestone history](evidence/design-and-history.md) for the navigation map, architecture, and earlier evidence.

The five real browser downloads are in `sample_exports/`. They include S0001, Data Science sorted by overall score or attendance descending, Grade A sorted by overall score descending, and the full class. Screenshots are in `evidence/screenshots/`.

To rerun the browser cases and recapture the evidence, stop any server using port 5000 and run:

```text
python -m pip install playwright==1.65.3
python -m playwright install chromium
python tests/capture_screenshots.py --output-dir browser_evidence
```

An installed Chrome or Edge can be selected with `--channel chrome` or `--channel msedge`. The script creates a temporary project copy and database, starts Flask, checks the browser workflows, and saves screenshots and downloads in the specified folder.

## Demo

1. Open **Load Dataset** and load or restore the instructor CSV. Check the 200 rows and preview.
2. In **Student Explorer**, search for S0001. Check Data Science, Year 2, 14 study hours, 90% attendance, overall 66.3 and grade D. Export the one-row CSV, open the student's details, then return and reset.
3. Select Data Science and sort by overall score descending. Export the 55 matches from page 2. Then add Year 2 and Grade C to narrow the display to three students.
4. View Analytics and switch between the program, grade, and study-hours charts.
5. Export Grade A by overall score descending. Confirm eight rows and S0193 first.
6. Submit the Load Dataset form with no file selected. The app reports the missing file and keeps the 200 records.

The app is a local Flask course project using synthetic data and a single SQLite store. Local users share that store. The analysis is descriptive and the associations are correlations. The app has no user accounts and is intended for local course use.

## Acknowledgments

Anisha Sharma's supplied Student Performance Dashboard source and Milestone 4 website evidence establish the project baseline. The instructor provided the synthetic CSV and assignment requirements. OpenAI Codex assisted with the final interface implementation, data validation, automated and browser tests, screenshots, documentation, and packaging.

The application uses Flask/Jinja, pandas, openpyxl, Matplotlib and NumPy. Fonts and the dashboard image are served from the project for offline use after installation. DM Sans and Instrument Serif are distributed under the SIL Open Font License. Both notices are included in `static/fonts/`. [DM Sans](https://github.com/google/fonts/tree/main/ofl/dmsans) · [Instrument Serif](https://github.com/google/fonts/tree/main/ofl/instrumentserif) · [Library photograph on Unsplash](https://images.unsplash.com/photo-1507842217343-583bb7270b66)
