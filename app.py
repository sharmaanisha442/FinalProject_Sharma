"""Student Performance Dashboard - Flask routes.

Run:  python app.py   then open http://127.0.0.1:5000
Routes only handle the request/response cycle; the real work happens in services/.
"""
import csv
import io
import os
import secrets
import sqlite3
from math import ceil
from pathlib import Path

from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_file, url_for)
from werkzeug.exceptions import RequestEntityTooLarge

from services.analytics import student_context, summarise
from services.charts import CHARTS, chart_png
from services.dataset_loader import (KNOWN_PROGRAMS, MAX_UPLOAD_BYTES, DatasetError,
                                     load_bytes, load_path)
from services.repository import COLUMNS, DuplicateIdError, StudentRepository
from services.rules import CSV_HEADERS, FIELDS, GRADE_BOUNDS, PASS_MARK, WEIGHTS, YEARS
from services.validator import PAGE_SIZES, parse_filters, parse_paging, validate_student

BASE_DIR = Path(__file__).resolve().parent
INSTRUCTOR_DATASET = BASE_DIR / "data" / "Student_Performance_Dataset.csv"


def create_app(test_config=None):
    app = Flask(__name__, instance_path=str(BASE_DIR / "instance"))
    app.config.update(
        SECRET_KEY=os.environ.get("DASHBOARD_SECRET") or secrets.token_hex(32),
        DATABASE=str(Path(app.instance_path) / "students.db"),
        # a little headroom over the loader's 2 MB check so it can show its own message
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES + 64 * 1024,
        SEED_FILE=str(INSTRUCTOR_DATASET),
        SEED_ERROR=None,
    )
    if test_config:
        app.config.update(test_config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)

    repo = StudentRepository(app.config["DATABASE"])
    if not repo.meta().get("source") and repo.count() == 0:
        try:
            records, report = load_path(app.config["SEED_FILE"])
            repo.seed_if_unloaded(records, report.filename, report)
        except FileNotFoundError:
            app.config["SEED_ERROR"] = (f"The instructor dataset was not found at "
                                        f"data/{Path(app.config['SEED_FILE']).name}. Upload it on the Load Dataset page.")
        except DatasetError as exc:
            app.config["SEED_ERROR"] = f"The instructor dataset could not be loaded: {exc}"
        except OSError:
            app.logger.exception("Unable to read the instructor dataset")
            app.config["SEED_ERROR"] = "The instructor dataset could not be opened. Try uploading a readable copy."
    app.extensions["repo"] = repo

    @app.context_processor
    def shared_template_values():
        meta = repo.meta()
        return {"record_count": repo.count(), "source": meta.get("source", "none"),
                "loaded_at": meta.get("loaded_at", "-"), "pass_mark": PASS_MARK,
                "grade_bands": GRADE_BOUNDS, "years": YEARS, "fields": FIELDS,
                "seed_error": app.config["SEED_ERROR"]}

    def active_filters(filters):
        """Validated filter values worth carrying into links (export, paging).

        Built from the parsed filters, so a value that was rejected (and ignored)
        is not passed on to the export or the page links.
        """
        defaults = {"program": "all", "grade": "all", "result": "all", "sort": "student_id", "order": "asc"}
        return {k: v for k, v in filters.items() if v not in (None, "") and defaults.get(k) != v}

    # ---------------------------------------------------------------- pages
    @app.get("/")
    def dashboard():
        return render_template("dashboard.html", active="dashboard", stats=summarise(repo.all()))

    @app.route("/dataset", methods=["GET", "POST"])
    def dataset():
        report, rejected_report = None, False
        if request.method == "POST":
            upload = request.files.get("file")
            mode = request.form.get("mode", "replace")
            try:
                if upload is None or not upload.filename:
                    raise DatasetError("Please choose a file before clicking Load dataset.")
                if mode not in ("replace", "merge"):
                    raise DatasetError("Choose Replace or Merge before loading the dataset.")
                records, report = load_bytes(upload.filename, upload.read(MAX_UPLOAD_BYTES + 1))
                store = repo.merge if mode == "merge" else repo.replace_all
                store(records, report.filename, report)
            except DatasetError as exc:
                flash(f"Upload rejected: {exc} Your {repo.count()} existing records were kept.", "error")
                report, rejected_report = exc.report, exc.report is not None
            except (OSError, sqlite3.Error):
                app.logger.exception("Dataset upload could not be processed")
                report = None
                flash("Upload could not be processed. Your existing records were kept. Try again.", "error")
            else:
                if mode == "merge":
                    flash(f"{report.valid_rows} records merged from {report.filename} (matching IDs updated).",
                          "success")
                else:
                    flash(f"{report.valid_rows} of {report.total_rows} rows loaded from {report.filename}.",
                          "success")
                app.config["SEED_ERROR"] = None
                if report.skipped_count:
                    flash(f"{report.skipped_count} row(s) were skipped - see the load report below.", "warning")
        return render_template("dataset.html", active="dataset", report=report or repo.load_report(),
                               rejected_report=rejected_report, preview=repo.all()[:10], weights=WEIGHTS,
                               csv_headers=CSV_HEADERS)

    @app.post("/dataset/reset")
    def reset_dataset():
        try:
            records, report = load_path(app.config["SEED_FILE"])
            repo.replace_all(records, report.filename, report)
        except FileNotFoundError:
            flash(f"Could not restore: data/{Path(app.config['SEED_FILE']).name} is missing. "
                  f"Your {repo.count()} current records were kept.", "error")
        except DatasetError as exc:
            flash(f"Could not restore the instructor dataset: {exc}", "error")
        except (OSError, sqlite3.Error):
            app.logger.exception("Instructor dataset could not be restored")
            flash("The instructor dataset could not be restored. Your existing records were kept.", "error")
        else:
            app.config["SEED_ERROR"] = None
            flash(f"Instructor dataset restored: {report.valid_rows} records from {report.filename}.", "success")
        return redirect(url_for("dataset"))

    @app.get("/students")
    def explorer():
        filters, errors = parse_filters(request.args)
        for message in errors:
            flash(message, "error")
        page, per_page = parse_paging(request.args)
        rows = repo.query(**filters)
        pages = max(1, ceil(len(rows) / per_page))
        page = min(page, pages)
        keep = active_filters(filters)
        return render_template("explorer.html", active="explorer", rows=rows[(page - 1) * per_page: page * per_page],
                               total=len(rows), filters=filters, args=request.args, filtered=summarise(rows),
                               page=page, pages=pages, per_page=per_page, page_sizes=PAGE_SIZES,
                               keep=keep, programs=KNOWN_PROGRAMS,
                               is_filtered=any(k not in ("sort", "order") for k in keep))

    @app.get("/students/reset")
    def reset_filters():
        flash(f"Filters cleared. Showing all {repo.count()} records.", "success")
        return redirect(url_for("explorer"))

    @app.get("/students/export.csv")
    def export_csv():
        filters, _ = parse_filters(request.args)
        rows = repo.query(**filters)
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(CSV_HEADERS)
        for r in rows:
            writer.writerow([str(r[c]).removesuffix(".0") if isinstance(r[c], float) else r[c] for c in COLUMNS])
        filtered = any(k not in ("sort", "order") for k in active_filters(filters))
        name = "filtered_students.csv" if filtered else "all_students.csv"
        data = io.BytesIO(buffer.getvalue().encode("utf-8"))
        return send_file(data, mimetype="text/csv", as_attachment=True, download_name=name)

    def _get_or_404(sid):
        student = repo.get(sid)
        if student is None:
            abort(404, description=f"No student with ID {sid.upper()} exists in the current dataset.")
        return student

    @app.get("/students/<sid>")
    def detail(sid):
        student = _get_or_404(sid)
        return render_template("detail.html", active="explorer", s=student,
                               ctx=student_context(student, repo.all()))

    @app.route("/students/new", methods=["GET", "POST"])
    def add_student():
        errors, form = {}, request.form
        if request.method == "POST":
            record, errors = validate_student(form)
            if not errors:
                try:
                    repo.add(record)
                except DuplicateIdError as exc:
                    errors["student_id"] = f"{exc} Choose another ID or edit that student instead."
                else:
                    flash(f"Student {record['student_id']} was added (overall {record['overall_score']:g}, "
                          f"grade {record['grade']}).", "success")
                    return redirect(url_for("detail", sid=record["student_id"]))
            flash("Please fix the highlighted fields.", "error")
        ids = [int(r["student_id"][1:]) for r in repo.all() if r["student_id"][1:].isdigit()]
        return render_template("form.html", active="add", errors=errors, form=form, editing=None,
                               programs=KNOWN_PROGRAMS, next_id=f"S{(max(ids) if ids else 0) + 1:04d}")

    @app.route("/students/<sid>/edit", methods=["GET", "POST"])
    def edit_student(sid):
        student = _get_or_404(sid)
        if request.method == "POST":
            form = request.form
            record, errors = validate_student(form, require_id=False)
            if not errors:
                repo.update(student["student_id"], record)
                flash(f"Changes to {student['student_id']} were saved (overall {record['overall_score']:g}, "
                      f"grade {record['grade']}).", "success")
                return redirect(url_for("detail", sid=student["student_id"]))
            flash("Please fix the highlighted fields.", "error")
        else:
            errors = {}
            form = {k: (f"{v:g}" if isinstance(v, float) else str(v)) for k, v in student.items()}
        return render_template("form.html", active="explorer", errors=errors, form=form, editing=student,
                               programs=KNOWN_PROGRAMS)

    @app.post("/students/<sid>/delete")
    def delete_student(sid):
        student = _get_or_404(sid)
        repo.delete(student["student_id"])
        flash(f"Student {student['student_id']} ({student['program']}) was removed.", "success")
        return redirect(url_for("explorer"))

    @app.get("/analytics")
    def analytics():
        return render_template("analytics.html", active="analytics", stats=summarise(repo.all()))

    def _chart_rows(program):
        rows = repo.all()
        return [r for r in rows if r["program"] == program] if program != "all" else rows

    @app.get("/charts")
    def charts():
        kind = request.args.get("kind", "program")
        if kind not in CHARTS:
            flash(f'"{kind}" is not a chart type. Showing the default chart instead.', "error")
            kind = "program"
        program = request.args.get("program", "all")
        if program != "all" and program not in KNOWN_PROGRAMS:
            flash(f'"{program}" is not a course program. Showing all programs.', "error")
            program = "all"
        return render_template("charts.html", active="charts", charts=CHARTS, kind=kind, program=program,
                               programs=KNOWN_PROGRAMS, stats=summarise(_chart_rows(program)))

    @app.get("/chart/<kind>.png")
    def chart_image(kind):
        if kind not in CHARTS:
            abort(404, description="Unknown chart type.")
        program = request.args.get("program", "all")
        if program != "all" and program not in KNOWN_PROGRAMS:
            program = "all"
        try:
            image = chart_png(kind, _chart_rows(program), "" if program == "all" else program)
        except Exception:  # a drawing problem should not take the whole site down
            app.logger.exception("chart %s failed", kind)
            return render_template("error.html", active="charts", code=500, title="Chart unavailable",
                                   message="The chart could not be drawn. Reload the chart or choose another view."), 500
        response = send_file(image, mimetype="image/png", as_attachment=request.args.get("download") == "1",
                             download_name=f"{kind}_chart.png")
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/health")
    def health():
        return {"status": "ok", "records": repo.count()}

    # ------------------------------------------------------------ errors
    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", active=None, code=404, title="Page not found",
                               message=getattr(error, "description", "")), 404

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(_error):
        flash("Upload rejected: the file is larger than 2 MB. Your existing records were kept.", "error")
        return redirect(url_for("dataset"))

    @app.errorhandler(500)
    def server_error(_error):
        return render_template("error.html", active=None, code=500, title="Something went wrong",
                               message="The request could not be completed. Please try again."), 500

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=5000, debug=False)
