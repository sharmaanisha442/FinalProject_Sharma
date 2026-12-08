"""Unit tests for loading, validation, storage, analytics and charts."""
import tempfile
import unittest
from io import BytesIO
from pathlib import Path

import pandas as pd

from services.analytics import summarise
from services.charts import CHARTS, make_chart
from services.dataset_loader import DatasetError, load_bytes, load_path
from services.repository import DuplicateIdError, StudentRepository
from services.rules import letter_grade, weighted_overall
from services.validator import parse_filters, validate_student

DATASET = Path(__file__).resolve().parents[1] / "data" / "Student_Performance_Dataset.csv"
HEADER = ("Student_ID,Program,Academic_Year,Study_Hours_Per_Week,Attendance_Percent,"
          "Assignment_Score,Midterm_Score,Final_Exam_Score,Overall_Score,Grade\n")


class LoaderTests(unittest.TestCase):
    def test_instructor_dataset_loads_all_rows(self):
        records, report = load_path(DATASET)
        self.assertEqual((report.total_rows, report.valid_rows, report.skipped_count), (200, 200, 0))
        self.assertEqual(report.repairs, [])  # every overall score and grade is already consistent
        self.assertEqual(report.notices, [])
        self.assertEqual(records[0], {
            "student_id": "S0001", "program": "Data Science", "academic_year": 2, "study_hours": 14.0,
            "attendance": 90.0, "assignment_score": 71.0, "midterm_score": 58.0, "final_exam_score": 69.0,
            "overall_score": 66.3, "grade": "D"})

    def test_bad_rows_are_skipped_and_reported(self):
        raw = (HEADER + "S0001,Data Science,2,14,90,71,58,69,66.3,D\n"
               "S0002,Data Science,5,6,93,68,65,63,65.1,D\n"          # year out of range
               "S0003,Biology,3,9,65,55,61,59,58.4,F\n"               # unknown program
               "S0004,Cybersecurity,2,24,abc,80,82,77,79.4,C\n"       # attendance not a number
               "S0001,Data Science,1,10,80,70,70,70,70,C\n")          # duplicate ID
        records, report = load_bytes("t.csv", raw.encode())
        self.assertEqual(len(records), 1)
        self.assertEqual(len(report.skipped), 3)
        self.assertEqual(report.duplicate_ids, [(6, "S0001")])
        self.assertIn("Academic_Year 5 is outside 1-4", report.skipped[0][1])

    def test_missing_overall_and_grade_are_filled(self):
        raw = HEADER + " s0009 , data science ,1,10,80,70,80,90,,\nS0010,Cybersecurity,2,20,85,90,90,90,90,B\n"
        records, report = load_bytes("t.csv", raw.encode())
        self.assertEqual(records[0]["student_id"], "S0009")
        self.assertEqual(records[0]["program"], "Data Science")
        self.assertEqual((records[0]["overall_score"], records[0]["grade"]), (81.0, "B"))
        self.assertEqual(records[1]["grade"], "A")  # wrong letter in the file is corrected
        self.assertEqual(len(report.repairs), 3)

    def test_unsupported_extension_rejected(self):
        with self.assertRaisesRegex(DatasetError, "not supported"):
            load_bytes("notes.txt", b"hello")

    def test_missing_column_rejected(self):
        with self.assertRaisesRegex(DatasetError, "Final_Exam_Score"):
            load_bytes("t.csv", b"Student_ID,Program,Academic_Year\nS0001,Data Science,2\n")

    def test_empty_file_and_header_only_rejected(self):
        with self.assertRaisesRegex(DatasetError, "empty"):
            load_bytes("t.csv", b"")
        with self.assertRaisesRegex(DatasetError, "no student records"):
            load_bytes("t.csv", HEADER.encode())

    def test_structurally_malformed_csv_and_workbook_are_rejected(self):
        fixtures = [
            ("temporary_duplicate_header.csv", HEADER.strip() + ",Student_ID\n", "Duplicate column"),
            ("temporary_extra_cell.csv", HEADER + "S0001,Data Science,2,14,90,71,58,69,66.3,D,extra\n",
             "more fields than the header"),
            ("temporary_broken_quotes.csv", HEADER + '"unclosed\n', "could not be read"),
            ("temporary_broken_workbook.xlsx", "not an Excel workbook", "workbook could not be read"),
        ]
        for name, raw, message in fixtures:
            with self.subTest(name=name), self.assertRaisesRegex(DatasetError, message):
                load_bytes(name, raw.encode())

    def test_report_identifies_invalid_rows_and_keeps_supplied_overall(self):
        raw = (HEADER + "\nS0001,Data Science,2,14,,71,58,69,66.3,D\n"
               "S0002,Data Science,2,14,90,71,58,69,75,C\n"
               "s0002,Data Science,2,14,90,71,58,69,,\n")
        records, report = load_bytes("temporary_row_checks.csv", raw.encode())
        self.assertEqual(records[0]["overall_score"], 75.0)
        self.assertEqual(report.skipped, [(3, "Attendance_Percent is missing")])
        self.assertEqual(report.duplicate_ids, [(5, "S0002")])
        self.assertEqual((report.cleaned_cells, report.repairs), (0, []))
        self.assertEqual(report.notices[0][0], 4)

    def test_xlsx_with_spaced_headers_supported(self):
        buffer = BytesIO()
        pd.DataFrame({"Student ID": ["S0300"], "Program": ["Cybersecurity"], "Academic Year": [3],
                      "Study Hours Per Week": [12], "Attendance Percent": [88], "Assignment Score": [80],
                      "Midterm Score": [70], "Final Exam Score": [75], "Overall Score": [75],
                      "Grade": ["C"]}).to_excel(buffer, index=False)
        records, _ = load_bytes("roster.xlsx", buffer.getvalue())
        self.assertEqual(records[0]["student_id"], "S0300")
        self.assertEqual(records[0]["overall_score"], 75.0)


class RepositoryAndAnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = StudentRepository(Path(self.tmp.name) / "t.db")
        self.repo.replace_all(load_path(DATASET)[0], "Student_Performance_Dataset.csv")

    def tearDown(self):
        self.tmp.cleanup()

    def test_search_by_student_id(self):
        self.assertEqual([r["student_id"] for r in self.repo.query(search="s0042")], ["S0042"])
        self.assertEqual(len(self.repo.query(search="S004")), 10)  # S0040-S0049
        self.repo.add({**self.repo.get("S0042"), "student_id": "S00421"})
        self.assertEqual([r["student_id"] for r in self.repo.query(search="S0042")], ["S0042"])

    def test_filters(self):
        self.assertEqual(len(self.repo.query(program="Data Science")), 55)
        self.assertEqual(len(self.repo.query(program="Data Science", year=2)), 10)
        self.assertEqual(len(self.repo.query(program="Cybersecurity", grade="B")), 7)
        self.assertEqual(len(self.repo.query(result="fail")), 34)
        self.assertEqual(len(self.repo.query(min_score=55, max_score=59.9)), 24)

    def test_sorting(self):
        cs2 = self.repo.query(program="Computer Science", year=2, sort="overall_score", order="desc")
        self.assertEqual([r["student_id"] for r in cs2[:3]], ["S0193", "S0094", "S0101"])
        self.assertEqual([r["student_id"] for r in self.repo.query(sort="study_hours")[:3]],
                         ["S0011", "S0074", "S0090"])
        self.assertEqual(self.repo.query(sort="attendance", order="desc")[0]["attendance"], 100)

    def test_summary_statistics(self):
        s = summarise(self.repo.all())
        self.assertEqual(s["count"], 200)
        self.assertAlmostEqual(s["mean"], 70.244)
        self.assertAlmostEqual(s["mean_attendance"], 78.74)
        self.assertAlmostEqual(s["mean_hours"], 16.17)
        self.assertEqual((s["max"], s["max_id"], s["min"], s["min_id"]), (94.1, "S0193", 44.1, "S0183"))
        self.assertEqual((s["passed"], s["failed"], s["pass_rate"]), (166, 34, 83.0))
        self.assertEqual([g["count"] for g in s["grades"]], [8, 31, 53, 74, 34])
        by_program = {g["program"]: round(g["mean"], 2) for g in s["by_program"]}
        self.assertEqual(by_program, {"Computer Science": 69.49, "Cybersecurity": 71.41,
                                      "Data Science": 68.29, "Information Technology": 72.39})
        self.assertAlmostEqual(s["r_hours"], 0.745, places=3)

    def test_add_update_delete(self):
        record = {"student_id": "S0201", "program": "Cybersecurity", "academic_year": 1, "study_hours": 12,
                  "attendance": 85, "assignment_score": 80, "midterm_score": 70, "final_exam_score": 75,
                  "overall_score": 75.0, "grade": "C"}
        self.repo.add(record)
        with self.assertRaises(DuplicateIdError):
            self.repo.add(record)
        self.repo.update("S0201", {**record, "final_exam_score": 95, "overall_score": 83.0, "grade": "B"})
        self.assertEqual(self.repo.get("s0201")["grade"], "B")
        self.assertTrue(self.repo.delete("S0201"))
        self.assertEqual(self.repo.count(), 200)

    def test_grade_rules(self):
        self.assertEqual([letter_grade(x) for x in (100, 90, 89.9, 60, 59.9)], ["A", "A", "B", "D", "F"])
        self.assertEqual(weighted_overall(71, 58, 69), 66.3)

    def test_every_chart_renders(self):
        rows = self.repo.all()
        for kind in CHARTS:
            fig = make_chart(kind, rows)
            self.assertTrue(fig.axes[0].get_title(), kind)
        make_chart("program", [])  # empty data shows a message instead of failing
        with self.assertRaises(ValueError):
            make_chart("radar", rows)

    def test_charts_show_zero_and_perfect_scores(self):
        record = self.repo.get("S0001")
        rows = [
            {**record, "overall_score": 0, "study_hours": 0, "attendance": 0, "grade": "F"},
            {**record, "overall_score": 100, "study_hours": 80, "attendance": 100, "grade": "A", "academic_year": 4},
        ]
        for kind in ("hours", "attendance", "box", "year"):
            with self.subTest(kind=kind):
                low, high = make_chart(kind, rows).axes[0].get_ylim()
                self.assertLess(low, 0)
                self.assertGreater(high, 100)
        bins = make_chart("histogram", rows).axes[0].patches
        self.assertEqual((bins[0].get_height(), bins[-1].get_height()), (1, 1))
        self.assertEqual(sum(bar.get_height() for bar in bins), 2)
        bars = make_chart("grades", rows).axes[0].patches
        self.assertEqual([bar.get_height() for bar in bars], [1, 0, 0, 0, 1])


class ValidatorTests(unittest.TestCase):
    def test_student_form_errors(self):
        _, errors = validate_student({"student_id": "42", "program": "Biology", "academic_year": "6",
                                      "study_hours": "-2", "attendance": "120", "assignment_score": "abc",
                                      "midterm_score": "", "final_exam_score": "70"})
        self.assertEqual(set(errors), {"student_id", "program", "academic_year", "study_hours", "attendance",
                                       "assignment_score", "midterm_score"})

    def test_overall_is_calculated_on_the_form(self):
        record, errors = validate_student({"student_id": "s0201", "program": "Data Science", "academic_year": "1",
                                           "study_hours": "10", "attendance": "90", "assignment_score": "80",
                                           "midterm_score": "70", "final_exam_score": "90"})
        self.assertEqual(errors, {})
        self.assertEqual((record["student_id"], record["overall_score"], record["grade"]), ("S0201", 81.0, "B"))

    def test_filter_validation(self):
        filters, errors = parse_filters({"min_score": "95", "max_score": "60", "year": "7", "search": "S00#"})
        self.assertEqual(len(errors), 3)
        self.assertIsNone(filters["min_score"])
        self.assertIsNone(filters["year"])
        self.assertEqual(filters["search"], "")


if __name__ == "__main__":
    unittest.main()
