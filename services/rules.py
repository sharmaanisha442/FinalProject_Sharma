"""Course rules shared by the loader, the forms, the queries and the charts.

Keeping them in one file means the pass mark or a grade band only has to
change in one place.
"""

from math import isfinite

PASS_MARK = 60  # instructor note: an overall score of 60 or higher passes

# Overall_Score in the instructor file is 30% assignment + 30% midterm + 40% final.
# I checked this against all 200 rows (every one matches to one decimal place).
WEIGHTS = {"assignment_score": 0.30, "midterm_score": 0.30, "final_exam_score": 0.40}

# Letter-grade bands (upper bound exclusive; 100.01 so a perfect 100 is an A).
GRADE_BOUNDS = {"A": (90, 100.01), "B": (80, 90), "C": (70, 80), "D": (60, 70), "F": (0, 60)}

# Database column -> (CSV header, label shown in the GUI)
FIELDS = {
    "student_id": ("Student_ID", "Student ID"),
    "program": ("Program", "Program"),
    "academic_year": ("Academic_Year", "Year"),
    "study_hours": ("Study_Hours_Per_Week", "Study hrs/week"),
    "attendance": ("Attendance_Percent", "Attendance %"),
    "assignment_score": ("Assignment_Score", "Assignment"),
    "midterm_score": ("Midterm_Score", "Midterm"),
    "final_exam_score": ("Final_Exam_Score", "Final exam"),
    "overall_score": ("Overall_Score", "Overall"),
    "grade": ("Grade", "Grade"),
}
CSV_HEADERS = [csv for csv, _ in FIELDS.values()]
YEARS = (1, 2, 3, 4)
MAX_STUDY_HOURS = 80  # a sanity bound; the instructor data runs from 2 to 30


def finite_number(text):
    value = float(text)
    if not isfinite(value):
        raise ValueError
    return value


def weighted_overall(assignment, midterm, final):
    total = (assignment * WEIGHTS["assignment_score"] + midterm * WEIGHTS["midterm_score"]
             + final * WEIGHTS["final_exam_score"])
    return round(total + 1e-9, 1)


def letter_grade(score):
    for letter, (low, high) in GRADE_BOUNDS.items():
        if low <= score < high:
            return letter
    return "F"


def passed(score):
    return score >= PASS_MARK
