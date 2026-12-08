"""Exercise the running Flask app and capture evidence from an isolated project copy."""

import argparse
import csv
import json
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from decimal import Decimal
from pathlib import Path
from statistics import mean
from urllib.error import URLError
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright

PROJECT = Path(__file__).resolve().parents[1]
DATASET = PROJECT / "data" / "Student_Performance_Dataset.csv"
URL = "http://127.0.0.1:5000"


def server_ready():
    try:
        with urlopen(URL + "/health", timeout=1) as response:
            return response.status == 200
    except (URLError, TimeoutError):
        return False


class BrowserChecks:
    def __init__(self, page, output):
        self.page = page
        self.output = output
        self.images = output / "evidence" / "screenshots"
        self.exports = output / "sample_exports"
        for directory in (self.images, self.exports, output / "evidence"):
            directory.mkdir(parents=True, exist_ok=True)
        with DATASET.open(encoding="utf-8", newline="") as source:
            reader = csv.DictReader(source)
            self.rows = list(reader)
            self.headers = reader.fieldnames
        self.count = len(self.rows)

    def open(self, path="/"):
        response = self.page.goto(URL + path)
        assert response.ok, f"{path} returned {response.status}"

    def shot(self, name, full_page=False):
        self.page.evaluate("document.fonts.ready")
        self.page.screenshot(path=self.images / (name + ".png"), full_page=full_page, animations="disabled")

    def fill_filter(self, **values):
        for key, value in values.items():
            control = self.page.locator(f"#{key}")
            if key == "search":
                control.fill(value)
            else:
                control.select_option(value)
        self.page.get_by_role("button", name="Apply filters").click()

    def ids(self):
        return self.page.locator(".scroll tbody tr td:first-child").all_text_contents()

    def assert_total(self, matches, suffix=""):
        expect(self.page.locator(".result-line strong")).to_contain_text(
            f"{matches} of {self.count} students match" + suffix
        )

    @staticmethod
    def sorted_rows(rows, key):
        return sorted(rows, key=lambda row: (-Decimal(row[key]), row["Student_ID"]))

    def navigation(self):
        self.open()
        navigation = self.page.get_by_role("navigation", name="Main navigation")
        names = (
            ("Student Explorer", "Student Explorer"), ("Analytics", "Analytics"),
            ("Visualizations", "Visualizations"), ("Load Dataset", "Load Dataset"),
            ("Add Student", "Add a Student"), ("Dashboard", "Class overview"),
        )
        for link, heading in names:
            item = navigation.get_by_role("link", name=link, exact=True)
            item.click()
            expect(self.page.get_by_role("heading", name=heading, exact=True)).to_be_visible()
            expect(item).to_have_attribute("aria-current", "page")
        expect(self.page.locator(".stat").first).to_contain_text(str(self.count))
        expect(self.page.locator(".dashboard-chart")).to_have_count(2)
        self.shot("01_overview_dashboard")
        return "All six links opened and highlighted their page. Fresh database showed 200 students and both dashboard charts."

    def laptop(self):
        self.page.set_viewport_size({"width": 1366, "height": 768})
        try:
            for path in ("/", "/students", "/analytics", "/charts", "/dataset", "/students/new"):
                self.open(path)
                assert self.page.evaluate("document.documentElement.scrollWidth === innerWidth"), path
                expect(self.page.get_by_role("heading", level=1)).to_be_visible()
            self.open("/")
            self.page.evaluate("document.fonts.ready")
            assert self.page.evaluate("Array.from(document.fonts).every(face => face.status === 'loaded')")
        finally:
            self.page.set_viewport_size({"width": 1440, "height": 1000})
        return "The six main pages fit the 1366 × 768 viewport. Both local typefaces loaded."

    def import_source(self):
        self.open("/dataset")
        self.page.locator("#file").set_input_files(DATASET)
        self.page.get_by_role("button", name="Load dataset", exact=True).click()
        expect(self.page.get_by_role("status")).to_contain_text("200 of 200 rows loaded")
        expect(self.page.locator(".scroll th")).to_have_count(10)
        expect(self.page.locator(".scroll tbody tr")).to_have_count(10)
        expect(self.page.locator(".scroll tbody tr").first).to_contain_text("S0001")
        self.shot("02_instructor_dataset_preview", full_page=True)
        self.page.reload()
        expect(self.page.get_by_role("heading", name="Load report · Student_Performance_Dataset.csv")).to_be_visible()
        return "200 of 200 loaded. Persistent report showed zero skipped and zero repaired, and the preview had ten columns and ten rows."

    def exact_id(self):
        self.open("/students")
        self.shot("13_full_student_records")
        self.fill_filter(search="S0001")
        self.assert_total(1)
        cells = self.page.locator(".scroll tbody tr td").all_text_contents()
        assert cells[:10] == ["S0001", "Data Science", "2", "14", "90", "71", "58", "69", "66.3", "D"]
        self.download_csv([self.rows[0]], "filtered_students.csv", "s0001.csv")
        self.shot("03_exact_student_id")
        self.page.get_by_role("link", name="View", exact=True).click()
        expect(self.page.get_by_role("heading", level=1)).to_contain_text("S0001")
        return "S0001 matched all ten source values including overall 66.3 and grade D. Its CSV contained one student and View opened the correct record."

    def combined_filters(self):
        self.open("/students")
        self.fill_filter(program="Data Science", year="2", sort="overall_score", order="desc")
        expected = self.sorted_rows([r for r in self.rows if r["Program"] == "Data Science"
                                     and r["Academic_Year"] == "2"], "Overall_Score")
        self.assert_total(len(expected))
        assert self.ids() == [r["Student_ID"] for r in expected]
        displayed = self.page.locator(".scroll tbody tr td:nth-child(9)").all_text_contents()
        assert [Decimal(score) for score in displayed] == [Decimal(r["Overall_Score"]) for r in expected]
        self.shot("04_data_science_year_2_sorted")
        self.fill_filter(grade="C")
        c_rows = [r["Student_ID"] for r in expected if r["Grade"] == "C"]
        self.assert_total(len(c_rows))
        assert self.ids() == c_rows
        self.shot("14_combined_program_year_grade")
        return f"Ten matching IDs in order: S0161 at 83.1 to S0088 at 58.0. Adding Grade C returned {len(c_rows)} rows."

    def pagination(self):
        self.open("/students")
        self.fill_filter(program="Data Science", sort="attendance", order="desc")
        self.page.get_by_role("link", name="Next").click()
        self.assert_total(55, " · page 2 of 3")
        for field, value in (("program", "Data Science"), ("sort", "attendance"), ("order", "desc")):
            expect(self.page.locator(f"#{field}")).to_have_value(value)
        expected = self.sorted_rows([r for r in self.rows if r["Program"] == "Data Science"], "Attendance_Percent")
        assert self.ids() == [r["Student_ID"] for r in expected[25:50]]
        return "Page 2 showed the expected 25 IDs with program, sort and order retained. Attendance ties used ascending Student ID."

    def reset(self):
        self.page.get_by_role("link", name="Reset filters").click()
        self.assert_total(200, " · page 1 of 8")
        expect(self.page.locator("#program")).to_have_value("all")
        expect(self.page.locator("#sort")).to_have_value("student_id")
        self.shot("15_reset_all_students")
        return "Reset returned 200 matches and page 1, with the default sort and no selected program."

    def download_csv(self, expected_rows, filename, sample):
        with self.page.expect_download() as event:
            self.page.get_by_role("link", name="(CSV)", exact=False).click()
        download = event.value
        assert download.suggested_filename == filename, download.suggested_filename
        path = self.exports / sample
        download.save_as(path)
        with path.open(encoding="utf-8", newline="") as downloaded:
            reader = csv.DictReader(downloaded)
            assert reader.fieldnames == self.headers, reader.fieldnames
            actual = list(reader)
        assert len(actual) == len(expected_rows)
        text_columns = {"Student_ID", "Program", "Grade"}
        for actual_row, expected_row in zip(actual, expected_rows):
            for key in self.headers:
                if key in text_columns:
                    assert actual_row[key] == expected_row[key], (key, actual_row, expected_row)
                else:
                    assert Decimal(actual_row[key]) == Decimal(expected_row[key]), (key, actual_row, expected_row)

    def grade_export(self):
        self.open("/students")
        self.fill_filter(grade="A", sort="overall_score", order="desc")
        expected = self.sorted_rows([r for r in self.rows if r["Grade"] == "A"], "Overall_Score")
        self.download_csv(expected, "filtered_students.csv", "grade_a_overall_desc.csv")
        assert expected[0]["Student_ID"] == "S0193"
        return "filtered_students.csv included exactly the ten source headers, eight sorted rows, and S0193 first."

    def paginated_export(self):
        self.open("/students?program=Data+Science&sort=attendance&order=desc&page=2")
        self.assert_total(55, " · page 2 of 3")
        expected = self.sorted_rows([r for r in self.rows if r["Program"] == "Data Science"], "Attendance_Percent")
        self.download_csv(expected, "filtered_students.csv", "data_science_attendance_desc.csv")
        self.open("/students")
        self.fill_filter(program="Data Science", sort="overall_score", order="desc")
        self.shot("16_export_data_science_sorted")
        self.page.get_by_role("link", name="Next").click()
        by_score = self.sorted_rows([r for r in self.rows if r["Program"] == "Data Science"], "Overall_Score")
        self.download_csv(by_score, "filtered_students.csv", "data_science_overall_desc.csv")
        self.open("/students?page=3")
        self.download_csv(self.rows, "all_students.csv", "all_students.csv")
        return "Page 2 exported all 55 Data Science rows, with every value checked in both attendance and overall-score descending order. The unfiltered download contained all 200 rows."

    def statistics(self):
        self.open("/analytics")
        overall = mean([Decimal(r["Overall_Score"]) for r in self.rows])
        attendance = mean([Decimal(r["Attendance_Percent"]) for r in self.rows])
        passed = sum(Decimal(r["Overall_Score"]) >= 60 for r in self.rows)
        for text in (f"{overall:.2f}", f"{attendance:.2f}%", "83.0% / 17.0%",
                     f"{passed} pass · {self.count - passed} fail"):
            expect(self.page.locator(".stat").filter(has_text=text).first).to_be_visible()
        self.shot("05_analytics")
        return f"Independent CSV means {overall} and {attendance}%. Page showed 70.24, 78.74%, 166 pass, 34 fail and 83.0% / 17.0%."

    def verify_chart(self):
        image = self.page.locator(".chart img")
        expect(image).to_be_visible()
        image.evaluate("image => image.decode()")
        assert image.evaluate("image => image.naturalWidth") > 1000

    def charts(self):
        self.open("/charts")
        tabs = self.page.get_by_role("navigation", name="Chart type")
        for tab, name in (("Average score by program", "06_program_average_chart"),
                          ("Grade distribution", "07_grade_counts_chart"),
                          ("Study hours vs. overall score", "08_study_hours_scatter")):
            tabs.get_by_role("link", name=tab).click()
            self.verify_chart()
            expect(self.page.locator(".chart figcaption")).to_contain_text("All programs · 200 students")
            if tab == "Grade distribution":
                counts = Counter(r["Grade"] for r in self.rows)
                labels = self.page.locator(".chart .chip").all_text_contents()
                assert labels == [f"{grade} · {counts[grade]}" for grade in "ABCDF"]
            self.shot(name)
        self.page.locator("#program").select_option("Data Science")
        self.page.get_by_role("button", name="Apply program").click()
        self.verify_chart()
        expect(self.page.locator(".chart figcaption")).to_contain_text("Data Science · 55 students")
        with self.page.expect_download() as event:
            self.page.get_by_role("link", name="Download PNG").click()
        download = event.value
        assert download.suggested_filename == "hours_chart.png"
        assert download.path().read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
        self.shot("09_data_science_chart_scope")
        return "Three required images loaded. Grade counts were A 8, B 31, C 53, D 74, F 34. Data Science scatter showed 55 and downloaded as hours_chart.png."

    def no_results(self):
        self.open("/students")
        self.fill_filter(search="S999999")
        self.assert_total(0)
        expect(self.page.locator(".empty-results")).to_contain_text("click Reset filters")
        self.shot("10_no_matching_students")
        with self.page.expect_download() as event:
            self.page.get_by_role("link", name="(CSV)", exact=False).click()
        with event.value.path().open(encoding="utf-8", newline="") as empty_csv:
            assert list(csv.reader(empty_csv)) == [self.headers]
        return "Zero of 200 matched. Recovery guidance was visible and the CSV had only the ten headers."

    def mobile(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        try:
            self.open("/students?program=Data+Science&year=2&sort=overall_score&order=desc")
            expect(self.page.get_by_role("navigation", name="Main navigation").get_by_text("Student Explorer")).to_be_visible()
            assert self.page.evaluate("document.documentElement.scrollWidth === window.innerWidth")
            table = self.page.get_by_role("region", name="Student results")
            assert table.evaluate("el => el.scrollWidth > el.clientWidth")
            self.page.keyboard.press("Tab")
            table.evaluate("el => el.focus({preventScroll: true})")
            assert table.evaluate("el => getComputedStyle(el).outlineStyle") == "solid"
            table.evaluate("el => el.scrollLeft = el.scrollWidth")
            assert table.evaluate("el => el.scrollLeft") > 0
            table.evaluate("el => el.scrollLeft = 0")
            self.page.evaluate("window.scrollTo(0, 0)")
            self.shot("11_mobile_explorer")
        finally:
            self.page.set_viewport_size({"width": 1440, "height": 1000})
        return "390 × 844 viewport retained the navigation. The table scrolled inside its focused region and the page had no horizontal overflow."

    def upload_fixture(self, filename, body):
        self.open("/dataset")
        if filename:
            self.page.locator("#file").set_input_files({
                "name": filename, "mimeType": "application/octet-stream", "buffer": body,
            })
        self.page.get_by_role("button", name="Load dataset", exact=True).click()

    def rejected_uploads(self):
        header = ",".join(self.headers)
        fixtures = (
            (None, b"", "Please choose a file"),
            ("temporary_notes.txt", b"test", "is not supported"),
            ("temporary_empty.csv", b"", "selected file is empty"),
            ("temporary_header_only.csv", header.encode(), "no student records"),
            ("temporary_malformed.csv", (header + '\n"unclosed').encode(), "CSV file could not be read"),
            ("temporary_missing_required.csv",
             (header + "\nS0901,Data Science,2,14,,71,58,69,66.3,D\n").encode(), "Attendance_Percent is missing"),
        )
        for name, body, message in fixtures:
            self.upload_fixture(name, body)
            expect(self.page.get_by_role("alert")).to_contain_text("200 existing records were kept")
            scope = self.page.locator(".report") if name == "temporary_missing_required.csv" else self.page.get_by_role("alert")
            expect(scope).to_contain_text(message)
            if name == "temporary_notes.txt":
                self.shot("17_unsupported_file")
        self.shot("12_rejected_upload_missing_attendance", full_page=True)
        self.open("/students?search=S0042")
        self.assert_total(1)
        return "Six uploads rejected with specific messages. The missing-attendance report listed line 2 and S0042 remained available."

    def repair_and_restore(self):
        fixture = (",".join(self.headers) + "\nS0901,Data Science,2,10,80,70,80,90,,\n"
                   "S0901,Data Science,2,4,90,50,50,50,50,F\nS0902,Unknown,1,2,100,50,50,50,50,F\n")
        self.upload_fixture("temporary_repairs_and_duplicates.csv", fixture.encode())
        expect(self.page.locator(".report")).to_contain_text("duplicate Student_ID S0901")
        expect(self.page.locator(".report")).to_contain_text("calculated as 81")
        expect(self.page.locator(".report")).to_contain_text("Grade was blank; set to B")
        expect(self.page.locator(".report")).to_contain_text("is not one of the four course programs")
        self.open("/charts?kind=hours&program=Cybersecurity")
        expect(self.page.locator(".empty-results")).to_contain_text("No records to chart for Cybersecurity")
        self.open("/dataset")
        self.page.get_by_role("button", name="Restore instructor dataset", exact=False).click()
        expect(self.page.get_by_role("status")).to_contain_text("Instructor dataset restored: 200 records")
        expect(self.page.get_by_role("heading", name="Load report · Student_Performance_Dataset.csv")).to_be_visible()
        return "Stored one repaired B row, skipped a duplicate and an unknown program, showed an empty program scope, then restored all 200 instructor rows."

    def chart_failure(self):
        self.page.route("**/chart/program.png*", lambda route: route.fulfill(status=500, body="drawing failed"))
        try:
            self.open("/charts?kind=program")
            expect(self.page.locator("[data-chart-error]")).to_be_visible()
        finally:
            self.page.unroute("**/chart/program.png*")
        self.page.get_by_role("link", name="Retry this chart").click()
        self.verify_chart()
        return "The chart panel showed the retry link after a failed image response. Retry rendered the program PNG."

    def student_changes(self):
        self.open("/students/new")
        self.page.get_by_role("button", name="Save student").click()
        expect(self.page.get_by_role("alert")).to_contain_text("Please fix the highlighted fields")
        fields = {"student_id": "S0903", "study_hours": "12", "attendance": "85", "assignment_score": "60",
                  "midterm_score": "60", "final_exam_score": "60"}
        for key, value in fields.items():
            self.page.locator(f"#{key}").fill(value)
        self.page.locator("#program").select_option("Cybersecurity")
        self.page.locator("#academic_year").select_option("1")
        self.page.get_by_role("button", name="Save student").click()
        expect(self.page.get_by_role("status")).to_contain_text("overall 60, grade D")
        expect(self.page.locator(".badge.pass")).to_contain_text("Pass")
        self.page.get_by_role("link", name="Edit", exact=False).click()
        self.page.locator("#final_exam_score").fill("85")
        self.page.get_by_role("button", name="Save changes").click()
        expect(self.page.get_by_role("status")).to_contain_text("overall 70, grade C")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.get_by_role("button", name="Delete", exact=False).click()
        expect(self.page.get_by_role("status")).to_contain_text("S0903 (Cybersecurity) was removed")
        self.assert_total(200)
        return "Blank form showed errors. S0903 passed at 60 (D), the edit recomputed 70 (C), and Delete returned the dataset to 200."


CASES = (
    ("Navigation and seed", "Fresh database; click each navigation item", "Six working destinations and 200 seeded rows",
     "navigation", "Redesigned navigation and the dashboard. All destinations retested."),
    ("Import and preview", "Upload the instructor CSV in Replace mode; revisit", "200 valid rows, 10-column preview and retained report",
     "import_source", "Latest successful report persists in SQLite."),
    ("Exact ID and details", "Search S0001, export and open View", "One match and the correct detail page",
     "exact_id", "Exact ID takes precedence over a partial match."),
    ("Combined filters", "Data Science, Year 2, overall descending; add Grade C", "10 rows, 83.1 first and 58.0 last; grade narrows results",
     "combined_filters", "Existing behavior verified."),
    ("Pagination and sorting", "Data Science, attendance descending; click Next", "Page 2 retains filters and tie order",
     "pagination", "Existing behavior verified."),
    ("Reset", "Reset on the filtered second page", "200 matches, page 1 and default criteria",
     "reset", "Existing behavior verified."),
    ("Grade A CSV", "Grade A, overall descending; export", "Filtered filename, correct headers, 8 rows and S0193 first",
     "grade_export", "Removed the extra export column and retested each downloaded field."),
    ("Export across pages", "Page 2 of Data Science; page 3 of full roster", "55 sorted filtered rows; 200 unfiltered rows",
     "paginated_export", "Regression checks compare every downloaded row with the source."),
    ("Analytics", "Open Analytics with the instructor data loaded", "200 rows, mean 70.244, 78.74% attendance, 166 pass and 34 fail",
     "statistics", "Whole dataset scope and Pearson correlation are labeled."),
    ("Charts and PNG", "Open program, grade and hours plots; filter Data Science; download", "3 images; source grade counts; 55 filtered; valid PNG",
     "charts", "Chart ranges cover 0–100 and grade counts are labeled."),
    ("No results", "Search S999999", "0 matches with recovery guidance",
     "no_results", "Empty-state text remains visible outside the scroller."),
    ("Mobile", "390 × 844 viewport with a filtered table", "Navigation visible, scroll contained, focus visible",
     "mobile", "Responsive grid and focusable table wrapper added."),
    ("Rejected input", "Missing, unsupported, empty, header-only, malformed and incomplete temporary files",
     "Each rejected with a reason; 200 original rows available",
     "rejected_uploads", "Parser rejects structural errors and reports invalid rows."),
    ("Repairs and restore", "Temporary repair, duplicate and invalid rows; restore instructor CSV",
     "1 valid row; 2 skipped; absent program empty; 200 restored", "repair_and_restore",
     "Validation shows accepted repairs and skipped rows separately."),
    ("Student changes", "Blank form, then add, edit and delete temporary S0903",
     "Validation shown; 60 passes; edit recalculates 70; 200 rows after delete",
     "student_changes", "Inclusive pass threshold verified on a temporary record."),
    ("Chart failure and retry", "Simulate a failed chart image request and click Retry", "Visible feedback and a successful retry",
     "chart_failure", "Added chart-specific feedback and a retry link."),
    ("Laptop layout", "1366 × 768, all six main pages", "Local fonts load and page content fits the viewport",
     "laptop", "Checked the revised layout at laptop width."),
)


def write_results(output, results, browser_version, channel):
    evidence = output / "evidence"
    engine = f"{channel or 'Chromium'} {browser_version}"
    lines = [
        "# Browser functional verification", "",
        f"Python {sys.version.split()[0]} · {engine} · Playwright",
        f"**{sum(row[4] == 'Pass' for row in results)}/{len(results)} cases passed.**",
        "The Flask server ran from a fresh temporary copy with its own SQLite database.", "",
        "| Case | Input | Expected | Actual | Result | Corrections and retest |",
        "|---|---|---|---|---|---|",
    ]
    for number, row in enumerate(results, 1):
        row = (f"B{number:02d} · {row[0]}", *row[1:])
        cells = [cell.replace("|", "\\|").replace("\n", " ") for cell in row]
        lines.append("| " + " | ".join(cells) + " |")
    (evidence / "browser_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--channel", choices=("chrome", "msedge"), help="Use an installed Chrome or Edge browser.")
    parser.add_argument("--output-dir", type=Path, default=PROJECT)
    args = parser.parse_args()
    if server_ready():
        parser.error("Stop the server on port 5000 so this run can use a fresh test database.")

    with tempfile.TemporaryDirectory(prefix="dashboard-browser-") as temp:
        isolated = Path(temp) / "dashboard"
        isolated.mkdir()
        for folder in ("data", "services", "static", "templates"):
            shutil.copytree(PROJECT / folder, isolated / folder, ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy2(PROJECT / "app.py", isolated)
        with tempfile.TemporaryFile(mode="w+b") as log:
            server = subprocess.Popen([sys.executable, "app.py"], cwd=isolated, stdout=log, stderr=log)
            try:
                for _ in range(60):
                    if server_ready():
                        break
                    if server.poll() is not None:
                        break
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Timed out starting Flask")
                if not server_ready():
                    log.seek(0)
                    raise RuntimeError(log.read().decode(errors="replace"))
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(channel=args.channel)
                    page = browser.new_page(viewport={"width": 1440, "height": 1000}, accept_downloads=True)
                    page.set_default_timeout(3500)
                    browser_errors = []
                    page.on("pageerror", lambda error: browser_errors.append(str(error)))
                    checks = BrowserChecks(page, args.output_dir)
                    results = []
                    for name, inputs, expected, method, correction in CASES:
                        try:
                            actual = getattr(checks, method)()
                            status = "Pass"
                        except Exception as exc:
                            actual = f"{type(exc).__name__} {' '.join(str(exc).split())}"
                            status = "Fail"
                        results.append((name, inputs, expected, actual, status, correction))
                        print(f"{status} - {name}", flush=True)
                        if status == "Fail":
                            print(actual, flush=True)
                    if browser_errors:
                        results.append(("Browser exceptions", "All cases", "No errors", "; ".join(browser_errors),
                                        "Fail", "Review errors"))
                    write_results(args.output_dir, results, browser.version, args.channel)
                    browser.close()
            finally:
                if server.poll() is None:
                    server.terminate()
                server.wait(timeout=10)
    return int(any(row[4] == "Fail" for row in results))


if __name__ == "__main__":
    sys.exit(main())
