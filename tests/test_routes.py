"""Integration tests that drive the Flask routes with the test client."""
import csv
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from app import create_app

HEADER = ("Student_ID,Program,Academic_Year,Study_Hours_Per_Week,Attendance_Percent,"
          "Assignment_Score,Midterm_Score,Final_Exam_Score,Overall_Score,Grade\n")


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "t.db")})
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp.cleanup()

    def page(self, url, **kw):
        response = self.client.get(url, **kw)
        return response.status_code, response.get_data(as_text=True)

    def test_instructor_dataset_seeded_on_first_run(self):
        code, html = self.page("/")
        self.assertEqual(code, 200)
        self.assertIn("70.24", html)
        self.assertIn("83.0%", html)

    def test_all_pages_open(self):
        for url in ("/", "/dataset", "/students", "/students/S0001", "/students/S0001/edit", "/students/new",
                    "/analytics", "/charts", "/charts?kind=grades&program=Data+Science"):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_search_filter_sort_and_paging(self):
        _, html = self.page("/students?search=S0042")
        self.assertIn("1 of 200 students match", html)
        _, html = self.page("/students?program=Data+Science&year=2&sort=overall_score&order=desc")
        self.assertIn("10 of 200 students match", html)
        _, html = self.page("/students")
        self.assertIn("page 1 of 8", html)

    def test_reset_filters(self):
        r = self.client.get("/students/reset", follow_redirects=True)
        self.assertIn("Filters cleared. Showing all 200 records.", r.get_data(as_text=True))

    def test_export_filtered_csv(self):
        r = self.client.get("/students/export.csv?grade=A&sort=overall_score&order=desc")
        lines = r.get_data(as_text=True).strip().splitlines()
        self.assertEqual(r.headers["Content-Disposition"], "attachment; filename=filtered_students.csv")
        self.assertEqual(len(lines), 9)  # header + 8 A students
        self.assertEqual(lines[1], "S0193,Computer Science,2,25,94,100,87,95,94.1,A")

    def test_upload_txt_rejected_and_data_kept(self):
        r = self.client.post("/dataset", data={"file": (BytesIO(b"abc"), "notes.txt")},
                             content_type="multipart/form-data")
        html = r.get_data(as_text=True)
        self.assertIn("not supported", html)
        self.assertIn("200 existing records were kept", html)

    def test_upload_with_bad_rows(self):
        csv = HEADER + "S0001,Data Science,2,14,90,71,58,69,66.3,D\nS0002,Data Science,2,6,93,168,65,63,65.1,D\n"
        r = self.client.post("/dataset", data={"file": (BytesIO(csv.encode()), "class_b.csv")},
                             content_type="multipart/form-data")
        html = r.get_data(as_text=True)
        self.assertIn("1 of 2 rows loaded", html)
        self.assertIn("Assignment_Score 168 is outside 0-100", html)

    def test_rejected_file_lists_bad_rows_and_keeps_the_previous_load_report(self):
        raw = HEADER + "S0001,Data Science,2,14,,71,58,69,66.3,D\n"
        response = self.client.post("/dataset", data={"file": (BytesIO(raw.encode()), "temporary_invalid.csv")})
        html = response.get_data(as_text=True)
        self.assertIn("Rejected upload", html)
        self.assertIn("Attendance_Percent is missing", html)
        self.assertIn("200 existing records were kept", html)
        self.assertIn("Load report &middot; Student_Performance_Dataset.csv", self.page("/dataset")[1])

    def test_storage_failure_rolls_back_dataset_replacement(self):
        repo = self.app.extensions["repo"]
        raw = HEADER + "S0201,Data Science,2,14,90,71,58,69,66.3,D\n"
        with patch("services.repository._INSERT", "INSERT INTO nonexistent_table VALUES (?)"), self.assertLogs():
            response = self.client.post("/dataset", data={"file": (BytesIO(raw.encode()), "temporary.csv")})
        self.assertIn("Upload could not be processed", response.get_data(as_text=True))
        self.assertEqual(repo.count(), 200)
        self.assertIsNotNone(repo.get("S0042"))

    def test_export_keeps_filtered_order_across_pages(self):
        dataset = Path(self.app.config["SEED_FILE"])
        with dataset.open(encoding="utf-8", newline="") as file:
            original = [r for r in csv.DictReader(file) if r["Program"] == "Data Science"]
        original.sort(key=lambda r: (-float(r["Attendance_Percent"]), r["Student_ID"]))
        response = self.client.get("/students/export.csv?program=Data+Science&sort=attendance&order=desc&page=2")
        records = list(csv.DictReader(response.get_data(as_text=True).splitlines()))
        self.assertEqual(len(records), 55)
        self.assertEqual(list(records[0]), list(original[0]))
        self.assertEqual([r["Student_ID"] for r in records], [r["Student_ID"] for r in original])

    def test_add_student_validation_and_success(self):
        r = self.client.post("/students/new", data={"student_id": "S0201", "program": "", "academic_year": "2",
                                                     "study_hours": "10", "attendance": "105",
                                                     "assignment_score": "80", "midterm_score": "70",
                                                     "final_exam_score": "75"})
        html = r.get_data(as_text=True)
        self.assertIn("Choose one of the four programs", html)
        self.assertIn("Attendance % must be between 0 and 100", html)
        r = self.client.post("/students/new", data={"student_id": "S0201", "program": "Cybersecurity",
                                                     "academic_year": "2", "study_hours": "10", "attendance": "95",
                                                     "assignment_score": "80", "midterm_score": "70",
                                                     "final_exam_score": "75"}, follow_redirects=True)
        self.assertIn("Student S0201 was added (overall 75, grade C)", r.get_data(as_text=True))

    def test_filter_errors_are_shown_not_crashing(self):
        code, html = self.page("/students?min_score=95&max_score=60")
        self.assertEqual(code, 200)
        self.assertIn("cannot be greater than the maximum", html)
        _, html = self.page("/students?search=S0999")
        self.assertIn("No students match these conditions", html)

    def test_chart_png_and_unknown_chart(self):
        r = self.client.get("/chart/program.png")
        self.assertEqual((r.status_code, r.mimetype), (200, "image/png"))
        self.assertTrue(r.data.startswith(b"\x89PNG"))
        self.assertEqual(self.client.get("/chart/radar.png").status_code, 404)

    def test_plot_failure_returns_feedback_and_charts_page_can_recover(self):
        with patch("app.chart_png", side_effect=ValueError("drawing failed")), self.assertLogs():
            response = self.client.get("/chart/hours.png")
        self.assertEqual(response.status_code, 500)
        self.assertIn("The chart could not be drawn", response.get_data(as_text=True))
        self.assertEqual(self.client.get("/chart/hours.png").mimetype, "image/png")

    def test_missing_student_404(self):
        code, html = self.page("/students/S9999")
        self.assertEqual(code, 404)
        self.assertIn("No student with ID S9999", html)

    def test_missing_seed_file_reported(self):
        app = create_app({"TESTING": True, "DATABASE": str(Path(self.tmp.name) / "empty.db"),
                          "SEED_FILE": str(Path(self.tmp.name) / "missing.csv")})
        html = app.test_client().get("/").get_data(as_text=True)
        self.assertIn("instructor dataset was not found", html)
        self.assertIn("No student records yet", html)

    def test_intentionally_empty_store_stays_empty_on_restart(self):
        repo = self.app.extensions["repo"]
        report = repo.load_report()
        repo.replace_all([repo.get("S0042")], report.filename, report)
        repo.delete("S0042")
        restarted = create_app({"TESTING": True, "DATABASE": repo.db_path})
        self.assertEqual(restarted.test_client().get("/health").json["records"], 0)


if __name__ == "__main__":
    unittest.main()
