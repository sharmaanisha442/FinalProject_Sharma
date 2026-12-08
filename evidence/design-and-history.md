# Student Performance Dashboard design and project history

Anisha Sharma · INFT 5103 Python Programming

## Current design baseline

The instructor and student presenter can use one local website to answer questions about class performance. Looking up a grade in a spreadsheet, comparing programs, and exporting the right subset otherwise require separate manual steps. The dashboard uses the same stored records for the table, summary statistics, charts, and downloads.

| Task | Steps in the browser | Measurable outcome with the instructor CSV |
| --- | --- | --- |
| Load and inspect | Open Load Dataset → restore the instructor file → open the full table. | The report accepts 200 unique students and the table shows all ten source attributes. |
| Find and export | Open Student Explorer → enter S0001 → apply → inspect the scores → export CSV. | One row matches and its supplied overall score is 66.3. |
| Compare programs | Open Visualizations → choose Average score by program → select a program → apply and download the chart. | Data Science contains 55 students and the mean rounds to 68.29. |

### Navigation and layout

```text
Dashboard ─┬─ Student Explorer ── Student details ── Edit / Delete
           │         └─ Filter, sort, page, reset, export CSV
           ├─ Analytics ── Class and program statistics
           ├─ Visualizations ── Chart and program selectors, PNG download
           ├─ Load Dataset ── Replace, merge, restore and review validation
           └─ Add Student ── Validate fields and open saved record
```

```text
Navigation       | Current page                         Dataset status
                 | Class overview                       Explore students
Dashboard        | Students  ·  Mean score  ·  Pass rate  ·  Attendance
Student Explorer | Program averages                 | Grade distribution
Analytics        | Comparison table                 | Student records →
Visualizations   | Highest and lowest scores
Load Dataset     |
Add Student      |
```

### Architecture and data flow

```text
Browser form → Flask route (app.py) → validator / dataset_loader
                                      ↓
                                StudentRepository ↔ SQLite
                                      ↓
                   filtered rows → Jinja table or csv.writer
                   analysis rows → pandas summaries or Matplotlib PNG
```

Flask preserves the route–service–template design documented for the earlier prototype. The loader normalizes file headers, validates row values and records line-specific problems before SQLite receives a change. A failed load leaves the prior dataset available. A second design challenge is keeping screen and download order consistent. Both routes call the same repository query, and only the screen paginates the result. The browser suite compares the entire downloaded selection against the instructor file.

## Milestone record

These notes describe the current implementation. The original proposal and a runnable academic-data Milestone 3 prototype were unavailable for verification.

| Stage | Evidence and timing |
| --- | --- |
| 1 · Proposal | The course scheduled design before dataset release. The site map, wireframe, users, workflows and goals above were documented for final review. An original proposal commit could not be identified. |
| 2 · Skeleton | The supplied PharmaCare Pro architecture report documents Flask, Jinja, route/service separation, a form, validation and five sample screen states in a pharmacy prototype. The final academic workspace retains these architectural choices. |
| 3 · Prototype | The PharmaCare status report for Milestone 4 describes the earlier sample workflow. This Git history starts later. Current browser tests exercise a successful search and invalid inputs in the final application. |
| 4 · Dataset integration | The supplied Student Performance Dashboard website-evidence PDF documents six destinations, the instructor's 200 records, seven charts, validation, filtering and export. The separate PharmaCare report describes a 20-row dataset in another workspace. The current academic project follows the 200-row evidence. |
| 5 · Final verification | The implementation, local tests, browser figures, download comparisons and extracted archive verification support the software handoff. The final PDF narrative and Blackboard submission are separate steps for the student. |

### Local commits

| Commit | What the commit actually records |
| --- | --- |
| `2eefc6a` | Import of the existing Milestone 4 dashboard and dataset. Earlier stages arrived together as source. |
| `bcea797` | Dashboard layout and responsive navigation. |
| `a078c3b` | Import and Explorer export verification. |
| `d508732` | Statistics and plots across the full score range. |
| `7c023d2` | Browser workflow verification and captures. |
| `f4e7a2f` | Milestone 5 installation and submission instructions. |
| `7af89c4` | Current design baseline and historical evidence reconciliation. |
| `6128b5a` | Revised dashboard, input and export corrections, and expanded verification covering the final workflows. |

The final evidence commit contains the captured screens, five downloads, test results, handoff notes and README. The ZIP includes its exact Git hash in `evidence/source-revision.txt`.

The current completion sequence is design reconciliation → interface and data corrections → browser evidence → clean ZIP verification. Original submission dates and personal reflections belong in the student's report.
