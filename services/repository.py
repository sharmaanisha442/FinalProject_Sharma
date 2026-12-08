"""SQLite storage for student records.

All SQL lives here so the Flask routes never build queries themselves.
Filter values are always passed as parameters (never pasted into the SQL
string), and sort columns come from a fixed whitelist.
"""
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import datetime

from .dataset_loader import LoadReport
from .rules import FIELDS, PASS_MARK

COLUMNS = list(FIELDS)  # student_id, program, ..., grade
SORT_COLUMNS = {
    "student_id": "student_id",
    "overall_score": "overall_score",
    "attendance": "attendance",
    "study_hours": "study_hours",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
    student_id       TEXT PRIMARY KEY,
    program          TEXT NOT NULL,
    academic_year    INTEGER NOT NULL CHECK (academic_year BETWEEN 1 AND 4),
    study_hours      REAL NOT NULL CHECK (study_hours >= 0),
    attendance       REAL NOT NULL CHECK (attendance BETWEEN 0 AND 100),
    assignment_score REAL NOT NULL CHECK (assignment_score BETWEEN 0 AND 100),
    midterm_score    REAL NOT NULL CHECK (midterm_score BETWEEN 0 AND 100),
    final_exam_score REAL NOT NULL CHECK (final_exam_score BETWEEN 0 AND 100),
    overall_score    REAL NOT NULL CHECK (overall_score BETWEEN 0 AND 100),
    grade            TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

_INSERT = (f"INSERT INTO students ({', '.join(COLUMNS)}) "
           f"VALUES ({', '.join(':' + c for c in COLUMNS)})")
_UPSERT = _INSERT + " ON CONFLICT(student_id) DO UPDATE SET " + ", ".join(
    f"{c}=excluded.{c}" for c in COLUMNS if c != "student_id")


class DuplicateIdError(ValueError):
    pass


class StudentRepository:
    def __init__(self, db_path):
        self.db_path = str(db_path)
        with closing(self._connect()) as db, db:
            existing = [r[1] for r in db.execute("PRAGMA table_info(students)")]
            if existing and "student_id" not in existing:
                # database left over from the Milestone 3 placeholder layout
                db.execute("DROP TABLE students")
            db.executescript(SCHEMA)

    def _connect(self):
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    # ---- dataset level -------------------------------------------------
    def seed_if_unloaded(self, records, source, report):
        """Initialize a new store once, even if another process starts concurrently."""
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM meta WHERE key = 'source'").fetchone() or db.execute(
                "SELECT 1 FROM students LIMIT 1"
            ).fetchone():
                return
            db.executemany(_INSERT, records)
            self._set_meta(db, source, report)

    def replace_all(self, records, source, report=None):
        with closing(self._connect()) as db, db:
            db.execute("DELETE FROM students")
            db.executemany(_INSERT, records)
            self._set_meta(db, source, report)

    def merge(self, records, source, report=None):
        """Insert new IDs and update the ones that already exist."""
        with closing(self._connect()) as db, db:
            db.executemany(_UPSERT, records)
            self._set_meta(db, source, report)

    def _set_meta(self, db, source, report):
        stamp = datetime.now().strftime("%b %d, %Y %I:%M %p")
        metadata = [("source", source), ("loaded_at", stamp)]
        if report is None:
            db.execute("DELETE FROM meta WHERE key = 'load_report'")
        else:
            metadata.append(("load_report", json.dumps(asdict(report))))
        db.executemany("INSERT INTO meta VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       metadata)

    def meta(self):
        with closing(self._connect()) as db:
            return dict(db.execute("SELECT key, value FROM meta WHERE key != 'load_report'"))

    def load_report(self):
        with closing(self._connect()) as db:
            row = db.execute("SELECT value FROM meta WHERE key = 'load_report'").fetchone()
            return LoadReport(**json.loads(row["value"])) if row else None

    def count(self):
        with closing(self._connect()) as db:
            return db.execute("SELECT COUNT(*) FROM students").fetchone()[0]

    def programs(self):
        with closing(self._connect()) as db:
            return [r[0] for r in db.execute("SELECT DISTINCT program FROM students ORDER BY program")]

    # ---- reads ---------------------------------------------------------
    def all(self):
        return self.query()

    def get(self, sid):
        with closing(self._connect()) as db:
            row = db.execute("SELECT * FROM students WHERE student_id = ?", (sid.upper(),)).fetchone()
            return dict(row) if row else None

    def query(self, search="", program="all", year=None, grade="all", result="all",
              min_score=None, max_score=None, sort="student_id", order="asc"):
        clauses, params = [], []
        search = (search or "").strip().upper()
        if search:
            # An exact ID wins even when a longer ID contains the same text.
            clauses.append("(student_id = ? OR ("
                           "NOT EXISTS (SELECT 1 FROM students WHERE student_id = ?) AND student_id LIKE ?))")
            params.extend((search, search, f"%{search}%"))
        if program and program != "all":
            clauses.append("program = ?"); params.append(program)
        if year is not None:
            clauses.append("academic_year = ?"); params.append(year)
        if grade and grade != "all":
            clauses.append("grade = ?"); params.append(grade)
        if result == "pass":
            clauses.append("overall_score >= ?"); params.append(PASS_MARK)
        elif result == "fail":
            clauses.append("overall_score < ?"); params.append(PASS_MARK)
        if min_score is not None:
            clauses.append("overall_score >= ?"); params.append(min_score)
        if max_score is not None:
            clauses.append("overall_score <= ?"); params.append(max_score)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        direction = "DESC" if order == "desc" else "ASC"
        order_by = f"{SORT_COLUMNS.get(sort, 'student_id')} {direction}, student_id ASC"
        with closing(self._connect()) as db:
            rows = db.execute(f"SELECT * FROM students{where} ORDER BY {order_by}", params).fetchall()
            return [dict(r) for r in rows]

    # ---- single-record changes ----------------------------------------
    def add(self, record):
        try:
            with closing(self._connect()) as db, db:
                db.execute(_INSERT, record)
        except sqlite3.IntegrityError:
            raise DuplicateIdError(f"Student ID {record['student_id']} already exists.") from None

    def update(self, sid, record):
        sets = ", ".join(f"{c}=:{c}" for c in COLUMNS if c != "student_id")
        with closing(self._connect()) as db, db:
            cur = db.execute(f"UPDATE students SET {sets} WHERE student_id=:student_id",
                             {**record, "student_id": sid})
            return cur.rowcount == 1

    def delete(self, sid):
        with closing(self._connect()) as db, db:
            return db.execute("DELETE FROM students WHERE student_id = ?", (sid,)).rowcount == 1
