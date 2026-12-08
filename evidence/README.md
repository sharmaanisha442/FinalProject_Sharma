# Final software evidence

Anisha Sharma · Student Performance Dashboard · Flask, Jinja, SQLite, pandas and Matplotlib

The browser captured these figures while Flask was running on Windows. Desktop captures use a 1440 × 1000 viewport. The upload and rejection figures include the full page so the report and preview can be read together. Open the original PNGs for full resolution. The separate browser checks also exercise a 1366 × 768 laptop and a 390 × 844 phone.

The [browser test log](browser_results.md) records actions, expectations, observations, outcomes, and corrections for each B-number below. The [Python test log](unittest_results.txt) records the named route, data and plotting checks. The [design and history notes](design-and-history.md) include the site map, architecture and Git checkpoints.

| Figure | Page and action | Observed result and caption | Test |
| --- | --- | --- | --- |
| [01 Overview](screenshots/01_overview_dashboard.png) | Dashboard, newly seeded instructor data | Four summary cards describe the 200 students. Program bars and the grade distribution link to the underlying data. | B01 |
| [02 Successful load](screenshots/02_instructor_dataset_preview.png) | Load Dataset → choose instructor CSV → Replace | The report accepts 200 of 200, with zero skips or repairs. The preview shows the ten attributes. | B02 |
| [03 One student](screenshots/03_exact_student_id.png) | Student Explorer → enter S0001 and apply | One Data Science student in Year 2, with 14 weekly hours, 90% attendance, overall 66.3, and grade D. [Downloaded CSV](../sample_exports/s0001.csv) | B03 |
| [04 Sorted results](screenshots/04_data_science_year_2_sorted.png) | Student Explorer → Data Science, Year 2, overall descending | Ten students match. S0161 leads with 83.1 and the last of the ten is S0088 with 58.0. | B04 |
| [05 Statistics](screenshots/05_analytics.png) | Analytics → entire class | The mean overall is 70.24 on screen, mean attendance 78.74%, and the range is 44.1–94.1. The class has 166 passes and 34 failures. | B09 |
| [06 Program comparison](screenshots/06_program_average_chart.png) | Visualizations → average score by program | Information Technology has the highest mean, 72.39. The four bars show scores out of 100 and each program's sample size. | B10 |
| [07 Grade counts](screenshots/07_grade_counts_chart.png) | Visualizations → Grade distribution | A, B, C, D and F have 8, 31, 53, 74 and 34 students. Counts and letters are printed on the chart. | B10 |
| [08 Weekly study hours](screenshots/08_study_hours_scatter.png) | Visualizations → Study hours vs. overall score | Points show the source hours and scores. Different point shapes distinguish the 166 passing and 34 failing students in grayscale. | B10 |
| [09 Scoped chart](screenshots/09_data_science_chart_scope.png) | Same chart → select Data Science → apply program | Scatter plot and caption cover 55 students. The browser also downloaded the corresponding PNG. | B10 |
| [10 No matches](screenshots/10_no_matching_students.png) | Student Explorer → search S999999 | The count is zero. The page explains how to recover and that the download contains only headers. | B11 |
| [11 Phone layout](screenshots/11_mobile_explorer.png) | Student Explorer at 390 × 844, Data Science and Year 2 | Six navigation choices and filter controls remain accessible. Keyboard focus and horizontal scrolling were checked on the results table. | B12 |
| [12 Invalid row](screenshots/12_rejected_upload_missing_attendance.png) | Load Dataset → upload a one-row CSV with blank attendance | The row report identifies line 2. The import fails and the existing 200 students remain available. | B13 |
| [13 Full roster](screenshots/13_full_student_records.png) | Student Explorer → open with default controls | Page 1 of 8 shows the ten source fields, derived result and detail link. [Full download](../sample_exports/all_students.csv) | B03, B08 |
| [14 Combined filters](screenshots/14_combined_program_year_grade.png) | Data Science, Year 2, Grade C, overall descending | All three matching IDs appear, S0004, S0044 and S0097. | B04 |
| [15 Reset](screenshots/15_reset_all_students.png) | Student Explorer → reset from a filtered second page | All 200 records return on page 1, sorted by ID ascending. | B06 |
| [16 Export selection](screenshots/16_export_data_science_sorted.png) | Data Science, overall descending → advance to page 2 and export | The screenshot shows the selected scope and export action. The download from page 2 contains all 55 rows with S0018 first at 92.2. [Downloaded CSV](../sample_exports/data_science_overall_desc.csv) | B08 |
| [17 Unsupported file](screenshots/17_unsupported_file.png) | Load Dataset → select a text file | The page identifies the unsupported format and confirms that 200 existing records were kept. | B13 |

The browser also opened and compared every data field and ID in the [Grade A download](../sample_exports/grade_a_overall_desc.csv) and the [Data Science attendance download](../sample_exports/data_science_attendance_desc.csv). For each sort, equal numeric values use ascending Student ID.

## Final rubric and dataset operations

| Milestone 5 criterion | Implementation and verification |
| --- | --- |
| Website design, GUI and navigation · 10 | Six connected destinations, linked student details, local typography, keyboard focus and responsive tables. B01, B03, B12, B17. |
| Dataset integration and handling · 15 | The original instructor CSV has SHA-256 `846547def69ff60f7c11edc7fd78c6412802103b47615f72bd53d9b16e426be1`. B02 verifies load and table display. Loader tests check normalized headers, values, 200 unique IDs, duplicate policy and repair reporting. |
| Search, filter and sort · 10 | B03–B06 and B11 cover ID lookup, combined program/year/grade filters, sorting, paging, reset and no matches. The independent CSV test compares every row for each individual filter and all six numeric sort directions. |
| Statistical analysis · 10 | B09 and the Python summary tests check count, unrounded mean 70.244, attendance, extremes, group statistics, and the inclusive pass boundary of 60. |
| Data visualization · 10 | B10 and the chart tests check the three required plots and all seven supported chart types. CSV-based checks compare the grade counts, program means and all scatter coordinates with the plotted marks. |
| Python, OOP and modular design · 15 | Flask routes instantiate `StudentRepository`. The loader returns validated rows and a `LoadReport`. Separate modules validate forms, aggregate records and draw charts. Responsibilities and data flow appear in the design notes and project README. |
| Export and save · 5 | B03, B07, B08 and B11 cover one row, a multi-page selection, a full roster and a header-only download. SQLite transactions store accepted records. B15 tests add, edit and delete. |
| Input validation and error handling · 5 | B11, B13–B16 and route tests cover empty selections, missing or malformed files, duplicate/invalid rows, incomplete forms, database rollback, chart failure and retry. |
| Testing and reliability · 5 | The two test logs contain the observed results and exact test names. Temporary data stores isolate the test fixtures from the working application. |
| Final project report and documentation · 10 | These figures, test records and downloads supply the evidence. The separate written report, personal reflections and submission are reserved for the student. |
| Source organization, README and execution · 5 | The project README covers installation, launch, dependencies, dataset location, limitations and acknowledgments. The ZIP includes a freshly seeded SQLite snapshot. |

## Changes verified at handoff

The earlier app accepted fractional study hours, allowed missing source headers, and exported an extra Result column. Final tests verify whole hours, all ten headers, the valid grade alphabet, and an export schema identical to the instructor file. The figure review also caught navigation icons rendering as solid black shapes. The shared icon style now supplies the outline and color, and the final browser captures use that correction.

Run `python app.py` from the project folder. A clean checkout seeds from `data/Student_Performance_Dataset.csv`. Uploads and edits affect the local SQLite store. Analytics covers all stored rows, while the Explorer summaries use the matching subset. The Visualizations page supports an independent program selection. GitHub publication was deferred for this local handoff.
