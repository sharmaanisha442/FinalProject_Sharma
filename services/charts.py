"""Matplotlib charts rendered to PNG for the Visualizations page.

Every chart is drawn from the rows currently stored in SQLite, so an upload,
an edit or a program filter changes the picture immediately.
"""
from io import BytesIO

import matplotlib
matplotlib.use("Agg")  # no GUI needed on a web server
import numpy as np  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

from .analytics import summarise, to_frame  # noqa: E402
from .rules import GRADE_BOUNDS, PASS_MARK  # noqa: E402

CHARTS = {
    "program": "Average score by program",
    "grades": "Grade distribution",
    "hours": "Study hours vs. overall score",
    "histogram": "Overall score distribution",
    "box": "Score spread by program",
    "attendance": "Attendance vs. overall score",
    "year": "Average score by academic year",
}

# The fill and marker also distinguish passing and failing records in scatter plots.
BLUE, ORANGE = "#3662cd", "#b64432"
INK, MUTED, GRID, REF = "#1d2940", "#52627a", "#e4ebf4", "#68758a"
GRADE_COLORS = ("#214fc5", "#278169", "#657bd2", "#8a7bc0", ORANGE)
SCORE_TICKS = range(0, 101, 20)
SCORE_LIMITS = (-4, 105)
SHORT = {"Computer Science": "Computer\nScience", "Information Technology": "Information\nTechnology",
         "Data Science": "Data\nScience", "Cybersecurity": "Cybersecurity"}


def _style(ax, grid_axis="y"):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#cbd5e1")
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.title.set_color(INK)
    ax.title.set_fontweight("bold")
    ax.xaxis.label.set_color(INK)
    ax.yaxis.label.set_color(INK)


def _pass_line(ax, vertical=False):
    draw = ax.axvline if vertical else ax.axhline
    draw(PASS_MARK, color=REF, linestyle="--", linewidth=1.3, label=f"Pass mark ({PASS_MARK})", zorder=2)


def _scatter_with_trend(ax, df, x_col, x_label, title, stats_r, unit):
    good = df[df["overall_score"] >= PASS_MARK]
    bad = df[df["overall_score"] < PASS_MARK]
    ax.scatter(good[x_col], good["overall_score"], s=40, color=BLUE, edgecolor="white", linewidth=1.2,
               label=f"Pass ({len(good)})", zorder=3)
    ax.scatter(bad[x_col], bad["overall_score"], s=48, color=ORANGE, marker="X", edgecolor="white",
               linewidth=0.8, label=f"Fail ({len(bad)})", zorder=3)
    if stats_r is not None:
        slope, intercept = np.polyfit(df[x_col], df["overall_score"], 1)
        xs = np.array([df[x_col].min(), df[x_col].max()])
        ax.plot(xs, intercept + slope * xs, color=INK, linewidth=2,
                label=f"Trend line (r = {stats_r:.2f}, {slope:+.2f} pts per {unit})", zorder=4)
    _pass_line(ax)
    ax.set(xlabel=x_label, ylabel="Overall score (points out of 100)",
           ylim=SCORE_LIMITS, yticks=SCORE_TICKS, title=title)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=2, frameon=False, fontsize=9)


def make_chart(kind, rows, subtitle=""):
    if kind not in CHARTS:
        raise ValueError(f"Unknown chart type: {kind}")
    fig = Figure(figsize=(9.2, 4.5), dpi=120, layout="constrained")
    ax = fig.subplots()
    if not rows:
        ax.text(0.5, 0.5, "No records to chart - load a dataset or widen the filter", ha="center",
                va="center", transform=ax.transAxes, color=MUTED)
        ax.set_axis_off()
        return fig
    df = to_frame(rows)
    stats = summarise(rows)
    suffix = f" ({subtitle})" if subtitle else ""

    if kind == "program":
        groups = sorted(stats["by_program"], key=lambda g: g["mean"])
        bars = ax.barh([g["program"] for g in groups], [g["mean"] for g in groups], height=0.56, color=BLUE)
        for bar, g in zip(bars, groups):
            middle = bar.get_y() + bar.get_height() / 2
            ax.annotate(f"{g['mean']:.2f}  (n = {g['count']})", (bar.get_width(), middle),
                        xytext=(6, 0), textcoords="offset points", va="center", fontsize=9.5, color=INK)
        _pass_line(ax, vertical=True)
        ax.set(xlabel="Average overall score (points out of 100)", ylabel="Academic program",
               xlim=(0, 118), xticks=SCORE_TICKS,
               title="Average overall score by program" + suffix)
        ax.legend(loc="upper right", frameon=False, fontsize=9)
        _style(ax, grid_axis="x")
        return fig

    elif kind == "grades":
        letters = list(GRADE_BOUNDS)
        counts = [g["count"] for g in stats["grades"]]
        bars = ax.bar(letters, counts, width=0.58, color=GRADE_COLORS)
        ax.bar_label(bars, padding=4, color=INK, fontweight="bold", fontsize=10)
        ax.set(xlabel="Letter grade", ylabel="Number of students",
               ylim=(0, max(2, max(counts) * 1.2)), title="Student count by grade" + suffix)
        ax.yaxis.get_major_locator().set_params(integer=True)

    elif kind == "hours":
        _scatter_with_trend(ax, df, "study_hours", "Study hours per week", "Study hours vs. overall score" + suffix,
                            stats["r_hours"], "extra hour")

    elif kind == "attendance":
        _scatter_with_trend(ax, df, "attendance", "Attendance (%)", "Attendance vs. overall score" + suffix,
                            stats["r_attendance"], "attendance point")

    elif kind == "histogram":
        ax.hist(df["overall_score"], bins=range(0, 101, 5), color=BLUE, edgecolor="white", linewidth=2,
                label="Students per 5-point bin")
        ax.axvline(stats["mean"], color=ORANGE, linewidth=2, label=f"Mean ({stats['mean']:.2f})")
        ax.axvline(stats["median"], color=INK, linestyle=":", linewidth=2, label=f"Median ({stats['median']:.2f})")
        _pass_line(ax, vertical=True)
        ax.set(xlabel="Overall score (5-point bins)", ylabel="Number of students",
               xlim=(-1, 101), xticks=range(0, 101, 10),
               title="Overall score distribution" + suffix)
        ax.legend(loc="upper right", frameon=False, fontsize=9)

    elif kind == "box":
        groups = sorted(stats["by_program"], key=lambda g: g["median"], reverse=True)
        data = [df.loc[df["program"] == g["program"], "overall_score"] for g in groups]
        positions = range(1, len(groups) + 1)
        ax.boxplot(data, positions=positions, widths=0.5, patch_artist=True, showfliers=False,
                   boxprops={"facecolor": "#dbeafe", "edgecolor": BLUE},
                   medianprops={"color": ORANGE, "linewidth": 2.5},
                   whiskerprops={"color": BLUE}, capprops={"color": BLUE})
        rng = np.random.default_rng(7)  # fixed seed so the jitter looks the same on every refresh
        for pos, values in zip(positions, data):
            ax.scatter(pos + rng.uniform(-0.16, 0.16, len(values)), values, s=12, color=BLUE, alpha=0.55,
                       zorder=3, label="Each student" if pos == 1 else None)
        ax.plot([], [], color=ORANGE, lw=2.5, label="Median")
        _pass_line(ax)
        ax.set_xticks(list(positions), [f"{SHORT.get(g['program'], g['program'])}\n(n = {g['count']})"
                                        for g in groups])
        ax.set(xlabel="Academic program", ylabel="Overall score (points out of 100)",
               ylim=SCORE_LIMITS, yticks=SCORE_TICKS,
               title="Score spread by program (box plot)" + suffix)
        ax.legend(loc="lower right", frameon=False, fontsize=9, ncols=3)

    else:  # year
        groups = stats["by_year"]
        years = [int(g["academic_year"]) for g in groups]
        means = [g["mean"] for g in groups]
        ax.plot(years, means, color=BLUE, linewidth=2, marker="o", markersize=8, markeredgecolor="white",
                markeredgewidth=1.5, label="Average overall score", zorder=3)
        for x, y, g in zip(years, means, groups):
            ax.annotate(f"{y:.2f}\n(n = {g['count']})", (x, y), xytext=(0, 10), textcoords="offset points",
                        ha="center", fontsize=8.5, color=INK)
        ax.axhline(stats["mean"], color=ORANGE, linewidth=1.5, linestyle="-.",
                   label=f"All-student mean ({stats['mean']:.2f})")
        _pass_line(ax)
        ax.set(xlabel="Academic year", ylabel="Average overall score", ylim=(-4, 114),
               yticks=SCORE_TICKS, xticks=[1, 2, 3, 4],
               xlim=(0.6, 4.4), title="Average overall score by academic year" + suffix)
        ax.legend(loc="lower right", frameon=False, fontsize=9)

    _style(ax)
    return fig


def chart_png(kind, rows, subtitle=""):
    buffer = BytesIO()
    make_chart(kind, rows, subtitle).savefig(buffer, format="png", facecolor="white")
    buffer.seek(0)
    return buffer


__all__ = ["CHARTS", "make_chart", "chart_png"]
