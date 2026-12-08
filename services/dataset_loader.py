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
import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from io import BytesIO, StringIO
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from .rules import FIELDS, MAX_STUDY_HOURS, YEARS, finite_number, letter_grade, weighted_overall

ALLOWED_EXTENSIONS = {".csv", ".xlsx"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024  # 2 MB, far more than a 200-row class file needs
KNOWN_PROGRAMS = ("Computer Science", "Cybersecurity", "Data Science", "Information Technology")
ID_PATTERN = re.compile(r"^[A-Z]{1,3}\d{1,6}$")
OVERALL_TOLERANCE = 0.5  # allowed gap between the file's overall score and the 30/30/40 formula

# normalised header -> database column
HEADER_MAP = {csv.lower(): column for column, (csv, _) in FIELDS.items()}
REQUIRED = [h for h in HEADER_MAP if h not in ("overall_score", "grade")]  # these two can be rebuilt


class DatasetError(ValueError):
    """A rejected file, with a row report when validation reached that stage."""

    def __init__(self, message, report=None):
        super().__init__(message)
        self.report = report


@dataclass
class LoadReport:
    filename: str
    total_rows: int = 0
    valid_rows: int = 0
    cleaned_cells: int = 0                            # extra spaces / letter case fixed
    skipped: list = field(default_factory=list)       # (line, reason)
    duplicate_ids: list = field(default_factory=list)  # (line, id)
    repairs: list = field(default_factory=list)       # (line, what was filled in or corrected)
    notices: list = field(default_factory=list)       # (line, discrepancy kept as supplied)

    @property
    def skipped_count(self):
        return len(self.skipped) + len(self.duplicate_ids)


def normalise_header(name):
    return re.sub(r"\s+", "_", str(name).strip().lower())


def _read_csv(raw):
    reader = csv.reader(StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    headers = next((row for row in reader if any(cell.strip() for cell in row)), [])
    records, lines = [], []
    next_line = reader.line_num + 1
    for row in reader:
        line, next_line = next_line, reader.line_num + 1
        if not row or (len(row) == 1 and not row[0].strip()):
            continue
        if len(row) > len(headers):
            raise DatasetError(f"CSV line {line} has more fields than the header.")
        records.append(row + [""] * (len(headers) - len(row)))
        lines.append(line)
    return pd.DataFrame(records, columns=headers, index=lines)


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
            frame = _read_csv(raw)
        else:
            sheet = pd.read_excel(BytesIO(raw), engine="openpyxl", header=None, dtype=str, keep_default_na=False)
            if sheet.empty:
                raise DatasetError("The selected file is empty.")
            frame = sheet.iloc[1:].copy()
            frame.columns = sheet.iloc[0]
            frame.index += 1  # DataFrame index is the Excel row number
    except DatasetError:
        raise
    except UnicodeDecodeError:
        raise DatasetError("The CSV file is not UTF-8 text. Re-save it as CSV UTF-8.") from None
    except csv.Error as exc:
        raise DatasetError(f"The CSV file could not be read: {exc}.") from None
    except (BadZipFile, InvalidFileException, ParseError, KeyError, OSError, ValueError):
        raise DatasetError("The Excel workbook could not be read. Choose a valid .xlsx workbook.") from None
    if len(frame.columns) == 0:
        raise DatasetError("The selected file is empty.")
    frame.columns = [normalise_header(c) for c in frame.columns]
    duplicates = [col for col, count in Counter(frame.columns).items() if col and count > 1]
    if duplicates:
        raise DatasetError("Duplicate column header(s): " + ", ".join(duplicates) + ".")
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


class _RowError(Exception):
    pass


def _numeric(row, column, low, high, whole=False):
    label = FIELDS[column][0]
    raw = str(row[column]).strip()
    if not raw:
        raise _RowError(f"{label} is missing")
    try:
        value = finite_number(raw)
    except ValueError:
        raise _RowError(f'{label} "{raw}" is not a number') from None
    if whole and not value.is_integer():
        raise _RowError(f"{label} {value:g} is not a whole number")
    if not low <= value <= high:
        raise _RowError(f"{label} {value:g} is outside {low}-{high}")
    return int(value) if whole else value


def _clean_row(row):
    """Validate a row and collect the changes to report if it is accepted."""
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
    cleaned_cells = (raw_id != sid) + (raw_program != match)
    repairs, notices = [], []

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
            notices.append(f"Overall_Score {record['overall_score']:g} differs from the "
                           f"30/30/40 weighting ({expected:g}); file value kept")
    else:
        record["overall_score"] = expected
        repairs.append(f"Overall_Score was blank; calculated as {expected:g}")

    derived = letter_grade(record["overall_score"])
    given = str(row["grade"]).strip().upper()
    if not given:
        repairs.append(f"Grade was blank; set to {derived}")
    elif given != derived:
        repairs.append(f'Grade "{str(row["grade"]).strip()}" did not match overall '
                       f"{record['overall_score']:g}; corrected to {derived}")
    elif given != str(row["grade"]):
        cleaned_cells += 1
    record["grade"] = derived
    return record, cleaned_cells, repairs, notices


def clean_rows(frame, filename="upload"):
    """Validate every row. Returns (records, LoadReport)."""
    report = LoadReport(filename=filename, total_rows=len(frame))
    records, seen = [], set()
    for line, row in frame.iterrows():
        try:
            record, cleaned_cells, repairs, notices = _clean_row(row)
        except _RowError as exc:
            report.skipped.append((line, str(exc)))
            continue
        if record["student_id"] in seen:
            report.duplicate_ids.append((line, record["student_id"]))
            continue
        seen.add(record["student_id"])
        records.append(record)
        report.cleaned_cells += cleaned_cells
        report.repairs.extend((line, message) for message in repairs)
        report.notices.extend((line, message) for message in notices)
    report.valid_rows = len(records)
    if not records:
        raise DatasetError("No valid student records were found.", report=report)
    return records, report


def load_bytes(filename, raw):
    return clean_rows(read_table(filename, raw), Path(filename).name)


def load_path(path):
    path = Path(path)
    return load_bytes(path.name, path.read_bytes())
