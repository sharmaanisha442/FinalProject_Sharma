"""Statistical summaries for the student performance dataset (pandas based)."""
import pandas as pd

from .repository import COLUMNS
from .rules import FIELDS, GRADE_BOUNDS, PASS_MARK, WEIGHTS

HOUR_BANDS = [(0, 10, "Under 10 hrs"), (10, 20, "10 to under 20 hrs"), (20, 1000, "20+ hrs")]


def to_frame(rows):
    return pd.DataFrame(rows, columns=COLUMNS)


def _group_table(df, key):
    """Count, averages and pass rate for each value of `key` (program or year)."""
    grouped = df.groupby(key).agg(
        count=("overall_score", "size"),
        mean=("overall_score", "mean"),
        median=("overall_score", "median"),
        attendance=("attendance", "mean"),
        hours=("study_hours", "mean"),
        passed=("overall_score", lambda s: int((s >= PASS_MARK).sum())),
    ).reset_index()
    grouped["pass_rate"] = 100 * grouped["passed"] / grouped["count"]
    return grouped.to_dict("records")


def summarise(rows):
    """Return every number shown on the Dashboard, Explorer and Analytics pages."""
    df = to_frame(rows)
    if df.empty:
        return {"count": 0}
    score, hours, attend = df["overall_score"], df["study_hours"], df["attendance"]
    n = len(df)
    passed = int((score >= PASS_MARK).sum())
    best, worst = df.loc[score.idxmax()], df.loc[score.idxmin()]

    def corr(other):
        return float(score.corr(other)) if n > 2 and other.nunique() > 1 and score.nunique() > 1 else None

    r_hours = corr(hours)
    slope = intercept = None
    if r_hours is not None:
        slope = float(((hours - hours.mean()) * (score - score.mean())).sum() / ((hours - hours.mean()) ** 2).sum())
        intercept = float(score.mean() - slope * hours.mean())

    counts = df["grade"].value_counts()
    grade_table = [{"grade": g, "band": "90–100" if g == "A" else ("Below 60" if g == "F" else f"{lo:g} to <{hi:g}"),
                    "count": int(counts.get(g, 0)), "share": 100 * float(counts.get(g, 0)) / n}
                   for g, (lo, hi) in GRADE_BOUNDS.items()]

    cumulative = 0
    for group in grade_table:
        group["start_pct"] = 100 * cumulative / n
        cumulative += group["count"]
        group["end_pct"] = 100 * cumulative / n

    bands = []
    for low, high, label in HOUR_BANDS:
        part = df[(hours >= low) & (hours < high)]
        if len(part):
            bands.append({"label": label, "count": len(part), "mean": float(part["overall_score"].mean()),
                          "pass_rate": 100 * float((part["overall_score"] >= PASS_MARK).mean())})

    by_program = _group_table(df, "program")
    best_program = max(by_program, key=lambda g: g["mean"])
    worst_program = min(by_program, key=lambda g: g["mean"])
    at_risk = df[score < PASS_MARK].sort_values(["overall_score", "student_id"])
    return {
        "count": n,
        "total_score": float(score.sum()),
        "mean": float(score.mean()),
        "median": float(score.median()),
        "std": float(score.std(ddof=1)) if n > 1 else 0.0,
        "q1": float(score.quantile(0.25)), "q3": float(score.quantile(0.75)),
        "min": float(score.min()), "min_id": worst["student_id"], "min_program": worst["program"],
        "max": float(score.max()), "max_id": best["student_id"], "max_program": best["program"],
        "range": float(score.max() - score.min()),
        "passed": passed, "failed": n - passed,
        "pass_rate": 100 * passed / n, "fail_rate": 100 * (n - passed) / n,
        "mean_attendance": float(attend.mean()),
        "mean_hours": float(hours.mean()), "median_hours": float(hours.median()),
        "mean_assignment": float(df["assignment_score"].mean()),
        "mean_midterm": float(df["midterm_score"].mean()),
        "mean_final": float(df["final_exam_score"].mean()),
        "r_hours": r_hours, "r_attendance": corr(attend),
        "slope": slope, "intercept": intercept,
        "grades": grade_table,
        "by_program": by_program,
        "best_program": best_program,
        "worst_program": worst_program,
        "program_gap": best_program["mean"] - worst_program["mean"],
        "by_year": _group_table(df, "academic_year"),
        "hour_bands": bands,
        "top": df.sort_values(["overall_score", "student_id"], ascending=[False, True]).head(5).to_dict("records"),
        "at_risk": at_risk.to_dict("records"),
        "at_risk_hours": float(at_risk["study_hours"].mean()) if len(at_risk) else None,
        "at_risk_attendance": float(at_risk["attendance"].mean()) if len(at_risk) else None,
    }


def student_context(student, rows):
    """Where one student sits relative to the whole class and to their own program."""
    df = to_frame(rows)
    peers = df[df["program"] == student["program"]]
    s = student["overall_score"]
    return {
        "components": [{"label": FIELDS[key][1], "weight_pct": round(weight * 100),
                        "score": student[key], "points": weight * student[key]} for key, weight in WEIGHTS.items()],
        "rank": int((df["overall_score"] > s).sum()) + 1, "count": len(df),
        "program_rank": int((peers["overall_score"] > s).sum()) + 1, "program_count": len(peers),
        "percentile": 100 * float((df["overall_score"] < s).sum()) / len(df),
        "diff_mean": s - float(df["overall_score"].mean()),
        "diff_program": s - float(peers["overall_score"].mean()),
        "program_mean": float(peers["overall_score"].mean()),
        "diff_hours": student["study_hours"] - float(df["study_hours"].mean()),
        "diff_attendance": student["attendance"] - float(df["attendance"].mean()),
        "passed": s >= PASS_MARK,
    }
