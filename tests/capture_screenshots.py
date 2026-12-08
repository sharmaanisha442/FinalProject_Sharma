"""Drive the running Flask app in Chrome and capture full-page evidence screenshots.

Usage: python tests/capture_screenshots.py OUT_DIR DATASET_CSV [VIEWPORT_WIDTH]
The app must already be running at http://127.0.0.1:5000. Screenshot 24 also expects a
second copy started without the dataset file at http://127.0.0.1:5001 (it is skipped if
that copy is not running).
"""
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5000"
NO_DATA = "http://127.0.0.1:5001"
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
DATASET = sys.argv[2]
WIDTH = int(sys.argv[3]) if len(sys.argv) > 3 else 1280
TMP = Path(tempfile.mkdtemp(prefix="evidence_inputs_"))
HEADER = ("Student_ID,Program,Academic_Year,Study_Hours_Per_Week,Attendance_Percent,"
          "Assignment_Score,Midterm_Score,Final_Exam_Score,Overall_Score,Grade\n")
(TMP / "notes.txt").write_text("this is not a dataset\n")
(TMP / "scores_only.csv").write_text("Student_ID,Program,Overall_Score\nS0001,Data Science,66.3\n")
(TMP / "messy_students.csv").write_text(HEADER +
    "S0301,Data Science,2,14,90,71,58,69,66.3,D\n"
    "S0302, cybersecurity ,3,20,88,80,75,90,,\n"           # blank overall + grade, untidy program
    "S0303,Computer Science,1,12,85,70,70,70,70,B\n"       # wrong grade letter
    "S0304,Computer Science,5,10,80,60,60,60,60,D\n"       # year out of range
    "S0305,Biology,2,10,80,60,60,60,60,D\n"                # unknown program
    "S0306,Information Technology,2,abc,80,60,60,60,60,D\n"  # hours not a number
    "S0307,Information Technology,2,10,80,105,60,60,73.5,C\n"  # score above 100
    "S0301,Data Science,2,15,91,72,59,70,67.3,D\n")        # duplicate ID


def snap(page, name):
    page.wait_for_load_state("networkidle")
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=True)
    print("saved", name)


def upload(page, path, mode="replace"):
    page.goto(BASE + "/dataset")
    page.set_input_files("#file", str(path))
    page.check(f"input[name=mode][value={mode}]")
    page.click('button:has-text("Load dataset")')


def explorer(page, search="", program=None, year=None, grade=None, result=None,
             min_score="", max_score="", sort=None, order=None):
    page.goto(BASE + "/students")
    if search:
        page.fill("#search", search)
    for selector, value in (("#program", program), ("#year", year), ("#grade", grade), ("#result", result),
                            ("#sort", sort), ("#order", order)):
        if value is not None:
            page.select_option(selector, value)
    if min_score:
        page.fill("#min_score", min_score)
    if max_score:
        page.fill("#max_score", max_score)
    page.click("text=Apply filters")


def fill_student(page, **values):
    for key, value in values.items():
        if key in ("program", "academic_year"):
            page.select_option(f"#{key}", value)
        else:
            page.fill(f"#{key}", value)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
    context = browser.new_context(viewport={"width": WIDTH, "height": 760}, device_scale_factor=2,
                                  accept_downloads=True)
    page = context.new_page()

    # A. loading, navigation and display
    upload(page, DATASET);                                   snap(page, "02_dataset_loaded")
    page.goto(BASE + "/");                                   snap(page, "01_dashboard")
    page.goto(BASE + "/students");                           snap(page, "03_dataset_display")
    page.goto(BASE + "/students/S0193");                     snap(page, "03b_student_detail")

    # B. data manipulation
    explorer(page, search="S0042");                          snap(page, "04_search_id")
    explorer(page, program="Data Science", year="2", sort="overall_score", order="desc")
    snap(page, "05_filter_program_year_sorted")
    explorer(page, result="fail", sort="study_hours", order="asc")
    snap(page, "06_filter_fail_sorted_hours")
    explorer(page, program="Cybersecurity", grade="B", sort="attendance", order="desc")
    snap(page, "07_combined_filters_attendance")
    page.click("text=Reset filters");                         snap(page, "08_reset_filters")
    explorer(page, grade="A", sort="overall_score", order="desc")
    with page.expect_download() as info:
        page.click("text=Export these")
    saved = TMP / info.value.suggested_filename
    info.value.save_as(saved)
    text = saved.read_text().replace("&", "&amp;").replace("<", "&lt;")
    page.set_content(f"<title>{saved.name}</title><body style='margin:0;font:17px Consolas,monospace'>"
                     f"<div style='background:#323639;color:#fff;padding:12px 16px;font:16px Segoe UI,sans-serif'>"
                     f"Downloaded file: {saved.name}</div><pre style='padding:12px 16px;margin:0'>{text}</pre>")
    snap(page, "09_export_csv")
    page.goto(BASE + "/students/new")
    fill_student(page, student_id="S0201", program="Cybersecurity", academic_year="2", study_hours="18",
                 attendance="92", assignment_score="84", midterm_score="78", final_exam_score="88")
    page.click("text=Save student");                          snap(page, "10_add_student")
    page.goto(BASE + "/students/S0201/edit"); page.fill("#final_exam_score", "95")
    page.click("text=Save changes");                          snap(page, "11_edit_student")
    page.once("dialog", lambda d: d.accept())
    page.click("button:has-text('Delete')");                 snap(page, "12_delete_student")

    # C. statistics and D. visualizations
    page.goto(BASE + "/analytics");                          snap(page, "13_analytics")
    kinds = ("program", "grades", "hours", "histogram", "box", "attendance", "year")
    for i, kind in enumerate(kinds):
        page.goto(f"{BASE}/charts?kind={kind}");             snap(page, f"14{'abcdefg'[i]}_chart_{kind}")
    page.goto(f"{BASE}/charts?kind=hours&program=Data+Science"); snap(page, "14h_chart_hours_data_science")

    # E. error handling and validation
    upload(page, TMP / "notes.txt");                         snap(page, "15_error_unsupported_file")
    upload(page, TMP / "scores_only.csv");                   snap(page, "16_error_missing_columns")
    explorer(page, min_score="95", max_score="60");          snap(page, "17_error_reversed_range")
    page.goto(BASE + "/students?search=S00%23&year=7");      snap(page, "18_error_invalid_search_year")
    explorer(page, search="S0999");                          snap(page, "19_no_results")
    page.goto(BASE + "/students/new")
    fill_student(page, student_id="42", study_hours="-3", attendance="120", assignment_score="abc",
                 midterm_score="", final_exam_score="70")
    page.click("text=Save student");                          snap(page, "20_error_form_fields")
    page.goto(BASE + "/students/new")
    fill_student(page, student_id="S0042", program="Data Science", academic_year="1", study_hours="10",
                 attendance="80", assignment_score="70", midterm_score="70", final_exam_score="70")
    page.click("text=Save student");                          snap(page, "21_error_duplicate_id")
    page.goto(BASE + "/students/S9999");                     snap(page, "22_error_404")
    upload(page, TMP / "messy_students.csv");                snap(page, "23_partial_load_report")
    try:
        page.goto(NO_DATA + "/");                            snap(page, "24_error_missing_dataset")
    except Exception as exc:  # second copy not running
        print("skipped 24:", exc)
    page.goto(BASE + "/dataset"); page.click("text=Restore instructor dataset")
    snap(page, "25_instructor_dataset_restored")
    browser.close()
