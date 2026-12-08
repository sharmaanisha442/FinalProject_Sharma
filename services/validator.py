"""Server-side validation for the student form and the Explorer filters."""
import re

from .dataset_loader import ID_PATTERN, KNOWN_PROGRAMS
from .repository import SORT_COLUMNS
from .rules import GRADE_BOUNDS, MAX_STUDY_HOURS, YEARS, finite_number, letter_grade, weighted_overall

SEARCH_PATTERN = re.compile(r"^[A-Za-z0-9]*$")
PAGE_SIZES = (25, 50, 100)

NUMBER_FIELDS = (  # form field, label, low, high, whole number?
    ("study_hours", "Study hours per week", 0, MAX_STUDY_HOURS, True),
    ("attendance", "Attendance %", 0, 100, False),
    ("assignment_score", "Assignment score", 0, 100, False),
    ("midterm_score", "Midterm score", 0, 100, False),
    ("final_exam_score", "Final exam score", 0, 100, False),
)


def validate_student(form, require_id=True):
    """Return (clean_record, errors). errors maps field name -> message.

    Overall score and grade are not typed in; they are calculated from the
    three component scores with the same 30/30/40 weighting as the dataset.
    """
    errors, clean = {}, {}
    if require_id:
        raw_id = (form.get("student_id") or "").strip().upper()
        if not raw_id:
            errors["student_id"] = "Student ID is required."
        elif not ID_PATTERN.match(raw_id):
            errors["student_id"] = "Student ID must look like S0201 (a letter followed by digits)."
        else:
            clean["student_id"] = raw_id

    program = form.get("program") or ""
    if program not in KNOWN_PROGRAMS:
        errors["program"] = "Choose one of the four programs."
    else:
        clean["program"] = program

    raw_year = (form.get("academic_year") or "").strip()
    if raw_year not in {str(y) for y in YEARS}:
        errors["academic_year"] = "Academic year must be 1, 2, 3 or 4."
    else:
        clean["academic_year"] = int(raw_year)

    for key, label, low, high, whole in NUMBER_FIELDS:
        raw = (form.get(key) or "").strip()
        if not raw:
            errors[key] = f"{label} is required."
            continue
        try:
            value = finite_number(raw)
        except ValueError:
            errors[key] = f"{label} must be a number."
            continue
        if not low <= value <= high:
            errors[key] = f"{label} must be between {low} and {high}."
        elif whole and not value.is_integer():
            errors[key] = f"{label} must be a whole number."
        else:
            clean[key] = int(value) if whole else value

    if not errors:
        clean["overall_score"] = weighted_overall(clean["assignment_score"], clean["midterm_score"],
                                                  clean["final_exam_score"])
        clean["grade"] = letter_grade(clean["overall_score"])
    return clean, errors


def parse_filters(args, programs=KNOWN_PROGRAMS):
    """Read Explorer query-string values. Returns (filters, errors list).

    A bad value never crashes the page: it is reported and then ignored.
    """
    errors = []
    search = (args.get("search") or "").strip()
    if len(search) > 12 or not SEARCH_PATTERN.fullmatch(search):
        errors.append("This is not a valid Student ID search. Use up to 12 letters and digits, e.g. S0042.")
        search = ""
    filters = {
        "search": search,
        "year": None,
    }
    choices = {
        "program": ("all", programs), "grade": ("all", GRADE_BOUNDS),
        "result": ("all", ("pass", "fail")), "sort": ("student_id", SORT_COLUMNS),
        "order": ("asc", ("asc", "desc")),
    }
    for key, (default, allowed) in choices.items():
        raw = args.get(key) or default
        filters[key] = raw if raw in allowed else default
        if raw != default and raw not in allowed:
            errors.append(f"Invalid {key} selection. The default was used.")
    raw_year = (args.get("year") or "").strip()
    if raw_year:
        if raw_year in {str(y) for y in YEARS}:
            filters["year"] = int(raw_year)
        else:
            errors.append(f'Academic year "{raw_year}" is not valid. Choose 1, 2, 3 or 4.')

    for key, label in (("min_score", "Minimum overall score"), ("max_score", "Maximum overall score")):
        raw = (args.get(key) or "").strip()
        filters[key] = None
        if not raw:
            continue
        try:
            value = finite_number(raw)
        except ValueError:
            errors.append(f'{label} "{raw}" is not a number.')
            continue
        if not 0 <= value <= 100:
            errors.append(f"{label} must be between 0 and 100.")
            continue
        filters[key] = value
    low, high = filters["min_score"], filters["max_score"]
    if low is not None and high is not None and low > high:
        errors.append(f"The minimum overall score ({low:g}) cannot be greater than the maximum ({high:g}).")
        filters["min_score"] = filters["max_score"] = None  # ignore the bad range instead of showing 0 rows
    return filters, errors


def parse_paging(args):
    """Page number and page size for the Explorer table (bad values fall back quietly)."""
    try:
        size = int(args.get("per_page", 25))
    except ValueError:
        size = 25
    size = size if size in PAGE_SIZES else 25
    try:
        page = max(1, int(args.get("page", 1)))
    except ValueError:
        page = 1
    return page, size
