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

# categorical slots, always used in this order
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
INK, MUTED, GRID, REF = "#1f2937", "#6b7280", "#e5e7eb", "#4b5563"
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
    ax.set(xlabel=x_label, ylabel="Overall score", ylim=(35, 102), title=title)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncols=4, frameon=False, fontsize=8.5)


def make_chart(kind, rows, subtitle=""):
    if kind not in CHARTS:
        raise ValueError(f"Unknown chart type: {kind}")
    fig = Figure(figsize=(8.4, 4.4), dpi=110, layout="constrained")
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
        groups = sorted(stats["by_program"], key=lambda g: g["mean"], reverse=True)
        names = [SHORT.get(g["program"], g["program"]) for g in groups]
        bars = ax.bar(names, [g["mean"] for g in groups], width=0.6, color=BLUE,
                      label="Average overall score")
        for bar, g in zip(bars, groups):
            cx = bar.get_x() + bar.get_width() / 2
            ax.annotate(f"{g['mean']:.2f}", (cx, bar.get_height()), xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontsize=9.5, fontweight="bold", color=INK)
            ax.annotate(f"n = {g['count']}", (cx, 0), xytext=(0, 5), textcoords="offset points",
                        ha="center", va="bottom", fontsize=8.5, color="white")
        _pass_line(ax)
        ax.set(xlabel="Academic program", ylabel="Average overall score", ylim=(0, 100),
               title="Average overall score by program" + suffix)
        ax.legend(loc="upper right", frameon=False, fontsize=9, ncols=2)

    elif kind == "grades":
        letters = [g["grade"] for g in stats["grades"] if g["count"]]
        counts = [g["count"] for g in stats["grades"] if g["count"]]
        palette = dict(zip(GRADE_BOUNDS, (BLUE, ORANGE, AQUA, YELLOW, MAGENTA)))
        wedges, _ = ax.pie(counts, colors=[palette[g] for g in letters], startangle=90, counterclock=False,
                           wedgeprops={"width": 0.42, "edgecolor": "white", "linewidth": 2})
        total = sum(counts)
        for wedge, letter, count in zip(wedges, letters, counts):
            angle = np.deg2rad((wedge.theta1 + wedge.theta2) / 2)
            x, y = 1.18 * np.cos(angle), 1.18 * np.sin(angle)
            ax.annotate(f"{letter}: {count} ({100 * count / total:.1f}%)", (x, y), ha="left" if x >= 0 else "right",
                        va="center", fontsize=9.5, color=INK)
        ax.text(0, 0.06, str(total), ha="center", va="center", fontsize=20, fontweight="bold", color=INK)
        ax.text(0, -0.16, "students", ha="center", va="center", fontsize=9, color=MUTED)
        ax.set_title("Grade distribution (A-F)" + suffix, color=INK, fontweight="bold")
        ax.legend(wedges, [f"{g} ({GRADE_BOUNDS[g][0]}+)" if g != "F" else "F (below 60)" for g in letters],
                  title="Letter grade", loc="center left", bbox_to_anchor=(1.12, 0.5), frameon=False, fontsize=9)
        ax.set_aspect("equal")
        return fig

    elif kind == "hours":
        _scatter_with_trend(ax, df, "study_hours", "Study hours per week", "Study hours vs. overall score" + suffix,
                            stats["r_hours"], "extra hour")

    elif kind == "attendance":
        _scatter_with_trend(ax, df, "attendance", "Attendance (%)", "Attendance vs. overall score" + suffix,
                            stats["r_attendance"], "attendance point")

    elif kind == "histogram":
        ax.hist(df["overall_score"], bins=range(40, 101, 5), color=BLUE, edgecolor="white", linewidth=2,
                label="Students per 5-point bin")
        ax.axvline(stats["mean"], color=ORANGE, linewidth=2, label=f"Mean ({stats['mean']:.2f})")
        ax.axvline(stats["median"], color=INK, linestyle=":", linewidth=2, label=f"Median ({stats['median']:.2f})")
        _pass_line(ax, vertical=True)
        ax.set(xlabel="Overall score (5-point bins)", ylabel="Number of students", xticks=range(40, 101, 5),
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
        ax.set(xlabel="Academic program", ylabel="Overall score", ylim=(35, 102),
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
        ax.set(xlabel="Academic year", ylabel="Average overall score", ylim=(50, 85), xticks=[1, 2, 3, 4],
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
