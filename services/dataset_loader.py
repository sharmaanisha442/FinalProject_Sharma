"""Reads, cleans and validates the student performance dataset (CSV or XLSX).

The instructor file (Student_Performance_Dataset.csv) has ten columns:
Student_ID, Program, Academic_Year, Study_Hours_Per_Week, Attendance_Percent,
Assignment_Score, Midterm_Score, Final_Exam_Score, Overall_Score, Grade.

Every row is checked on its own, so one bad row does not throw away the whole
upload. Rows that fail are skipped and listed in the load report. Two values can
be repaired instead of rejected:
  * a blank Overall_Score is calculated from the three component scores, and
  * a blank or inconsistent Grade is re-derived from the overall score.
"""
import re
from dataclasses import dataclass, field
from io import BytesIO
from math import isfinite
from pathlib import Path

import pandas as pd

from .rules import FIELDS, MAX_STUDY_HOURS, YEARS, letter_grade, weighted_overall

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB, far more than a 200-row class file needs
KNOWN_PROGRAMS = ("Computer Science", "Cybersecurity", "Data Science", "Information Technology")
ID_PATTERN = re.compile(r"^[A-Z]{1,3}\d{1,6}$")
OVERALL_TOLERANCE = 0.5  # allowed gap between the file's overall score and the 30/30/40 formula

# normalised header -> database column
HEADER_MAP = {csv.lower(): column for column, (csv, _) in FIELDS.items()}
REQUIRED = [h for h in HEADER_MAP if h not in ("overall_score", "grade")]  # these two can be rebuilt


class DatasetError(ValueError):
    """Raised when a file cannot be used at all (wrong type, empty, missing columns)."""


@dataclass
class LoadReport:
    filename: str
    total_rows: int = 0
    valid_rows: int = 0
    cleaned_cells: int = 0                            # extra spaces / letter case fixed
    skipped: list = field(default_factory=list)       # (line, reason)
    duplicate_ids: list = field(default_factory=list)  # (line, id)
    repairs: list = field(default_factory=list)       # (line, what was filled in or corrected)

    @property
    def skipped_count(self):
        return len(self.skipped) + len(self.duplicate_ids)


def normalise_header(name):
    return re.sub(r"\s+", "_", str(name).strip().lower())


def read_table(filename, raw):
    """Turn uploaded bytes into a DataFrame of strings, or raise DatasetError."""
    if not filename:
        raise DatasetError("Please choose a file before clicking Load dataset.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise DatasetError(f'"{Path(filename).name}" is not supported. Accepted formats: .csv or .xlsx.')
    if len(raw) > MAX_UPLOAD_BYTES:
        raise DatasetError("File is larger than 2 MB. Please upload a smaller file.")
    if not raw.strip():
        raise DatasetError("The selected file is empty.")
    try:
        if ext == ".csv":
            text = raw.decode("utf-8-sig")
            frame = pd.read_csv(BytesIO(text.encode("utf-8")), dtype=str, keep_default_na=False)
        else:
            frame = pd.read_excel(BytesIO(raw), dtype=str, keep_default_na=False)
    except UnicodeDecodeError:
        raise DatasetError("The CSV file is not UTF-8 text. Re-save it as CSV UTF-8.") from None
    except pd.errors.EmptyDataError:
        raise DatasetError("The selected file is empty.") from None
    except Exception as exc:  # corrupted xlsx, broken CSV quoting, etc.
        raise DatasetError(f"The file could not be read ({type(exc).__name__}).") from None
    frame.columns = [normalise_header(c) for c in frame.columns]
    missing = [FIELDS[HEADER_MAP[h]][0] for h in REQUIRED if h not in frame.columns]
    if missing:
        raise DatasetError("Missing required column(s): " + ", ".join(missing)
                           + ". Check that the file is the student performance dataset.")
    if frame.empty:
        raise DatasetError("The file has a header row but no student records.")
    for optional in ("overall_score", "grade"):
        if optional not in frame.columns:
            frame[optional] = ""
    return frame.rename(columns=HEADER_MAP)


def _number(text):
    value = float(text)
    if not isfinite(value):
        raise ValueError
    return value


class _RowError(Exception):
    pass


def _numeric(row, column, low, high, whole=False):
    label = FIELDS[column][0]
    raw = str(row[column]).strip()
    if not raw:
        raise _RowError(f"{label} is missing")
    try:
        value = _number(raw)
    except ValueError:
        raise _RowError(f'{label} "{raw}" is not a number') from None
    if whole and not value.is_integer():
        raise _RowError(f"{label} {value:g} is not a whole number")
    if not low <= value <= high:
        raise _RowError(f"{label} {value:g} is outside {low}-{high}")
    return int(value) if whole else value


def _clean_row(row, line, report):
    """Return a clean record dict for one row, or raise _RowError with the reason."""
    raw_id = str(row["student_id"])
    sid = raw_id.strip().upper()
    if not sid:
        raise _RowError("Student_ID is blank")
    if not ID_PATTERN.match(sid):
        raise _RowError(f'Student_ID "{raw_id.strip()}" is not in the expected format (e.g. S0001)')

    raw_program = str(row["program"])
    program = " ".join(raw_program.split())
    if not program:
        raise _RowError("Program is blank")
    match = next((p for p in KNOWN_PROGRAMS if p.lower() == program.lower()), None)
    if match is None:
        raise _RowError(f'Program "{program}" is not one of the four course programs')
    report.cleaned_cells += (raw_id != sid) + (raw_program != match)

    record = {"student_id": sid, "program": match,
              "academic_year": _numeric(row, "academic_year", min(YEARS), max(YEARS), whole=True),
              "study_hours": _numeric(row, "study_hours", 0, MAX_STUDY_HOURS),
              "attendance": _numeric(row, "attendance", 0, 100)}
    for column in ("assignment_score", "midterm_score", "final_exam_score"):
        record[column] = _numeric(row, column, 0, 100)
    expected = weighted_overall(record["assignment_score"], record["midterm_score"], record["final_exam_score"])

    if str(row["overall_score"]).strip():
        record["overall_score"] = _numeric(row, "overall_score", 0, 100)
        if abs(record["overall_score"] - expected) > OVERALL_TOLERANCE:
            report.repairs.append((line, f"Overall_Score {record['overall_score']:g} does not match the "
                                         f"30/30/40 weighting ({expected:g}); file value kept"))
    else:
        record["overall_score"] = expected
        report.repairs.append((line, f"Overall_Score was blank; calculated as {expected:g}"))

    derived = letter_grade(record["overall_score"])
    given = str(row["grade"]).strip().upper()
    if not given:
        report.repairs.append((line, f"Grade was blank; set to {derived}"))
    elif given != derived:
        report.repairs.append((line, f'Grade "{str(row["grade"]).strip()}" did not match overall '
                                     f"{record['overall_score']:g}; corrected to {derived}"))
    elif given != str(row["grade"]):
        report.cleaned_cells += 1
    record["grade"] = derived
    return record


def clean_rows(frame, filename="upload"):
    """Validate every row. Returns (records, LoadReport)."""
    report = LoadReport(filename=filename, total_rows=len(frame))
    records, seen = [], set()
    for index, row in frame.iterrows():
        line = index + 2  # +1 for the header row, +1 because spreadsheets count from 1
        try:
            record = _clean_row(row, line, report)
        except _RowError as exc:
            report.skipped.append((line, str(exc)))
            continue
        if record["student_id"] in seen:
            report.duplicate_ids.append((line, record["student_id"]))
            continue
        seen.add(record["student_id"])
        records.append(record)
    report.valid_rows = len(records)
    if not records:
        raise DatasetError("No valid student records were found, so the current data was kept.")
    return records, report


def load_bytes(filename, raw):
    return clean_rows(read_table(filename, raw), Path(filename).name)


def load_path(path):
    path = Path(path)
    return load_bytes(path.name, path.read_bytes())
