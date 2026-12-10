"""The charts of the full RAG run (docs/results/rag.md), drawn from the comparison's CSV.

    uv run python runs/2026-11-28_rag_full_figures.py results/rag-full

Reads <results>/rag_compare.csv, which runs/2026-11-26_rag_pilot_compare.py writes, and the report's items.csv for the
number of problems and parts of each exam and group, and draws
- rag_scores.png: each model's score without and with the excerpts, on all parts, on each kind of part and on the
  parts with and without figures in the question;
- rag_by_group.png: the change per group of parts and model, with its 95% paired bootstrap interval over the
  problems, framed where the interval excludes zero;
- rag_by_exam.png: the change per exam and model, framed likewise.
All go into docs/results/figures/rag-full/. No exam text.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

from analysis import (
    BLUE,
    GRID,
    INK,
    LABEL,
    MUTED,
    NUMBER,
    SECONDARY,
    SMALL,
    SURFACE,
    frame,
    ink_for,
    style,
)

OUT = ROOT / "docs/results/figures/rag-full"
MODELS = ("DeepSeek V4.1 Flash 1017", "Qwen 3.6 35B", "Gemma 4 31B", "Apertus v1.5 70B")
# the courses as docs/results/rag.md names them
COURSES = {"baustatik-i": "Baustatik I", "baustatik-ii": "Baustatik II",
           "geodaetische-messtechnik": "Geodätische Messtechnik", "geologie-und-petrographie": "Geologie und Petrographie",
           "grundbau": "Grundbau", "hydraulik": "Hydraulik", "hydrology": "Hydrology",
           "stahlbeton-i-ii": "Stahlbeton I und II", "verkehrsplanung-verkehr-i": "Verkehrsplanung",
           "wasserbau": "Wasserbau"}
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]  # as in the chart per exam of correct-v3
# the groups of rag_compare.csv in the order of the charts: (header above the group or None, group, label)
GROUPS = [(None, "all exams", "All questions"),
          ("Question type", "explanation", "Explanation"),
          (None, "choice", "Multiple choice or true/false"),
          (None, "derivation", "Calculation"),
          (None, "drawing", "Drawing"),
          ("Does the question show a figure?", "figures in the question", "Yes"),
          (None, "no figures in the question", "No"),
          ("Explanations, by figure", "explanation, figures in the question", "Explanation, question with a figure"),
          (None, "explanation, no figures in the question", "Explanation, question without a figure"),
          ("Calculations, by figure", "derivation, figures in the question", "Calculation, question with a figure"),
          (None, "derivation, no figures in the question", "Calculation, question without a figure")]
SCORE_GROUPS = 7  # the before-and-after chart shows the first seven: all parts, the four kinds, figures or not


def display(model: str) -> str:
    """The model's name in the charts: without the server's suffix 1017 (docs/benchmark.md explains the rename)."""
    return model.replace(" 1017", "")


def kind(types: set) -> str:
    """As runs/2026-11-26_rag_pilot_compare.py groups the answer types of the question database."""
    if "derivation" in types:
        return "derivation"
    if types <= {"explanation", "choice"}:
        return "explanation" if "explanation" in types else "choice"
    return "drawing"


def bench(results: Path) -> dict:
    """Per exam (course id) and per group of parts: the problems, the parts, and for each exam its explanation and
    choice parts, from the report's items."""
    report = next((results / "_reports").glob("*~bare+continue"))
    parts = {}
    with (report / "items.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            k = kind(set(row["answer_type"].split("+")))
            figure = "figures in the question" if int(row["question_figures"]) else "no figures in the question"
            groups = {"all exams", k, figure}
            if k in ("explanation", "derivation"):
                groups.add(f"{k}, {figure}")
            parts[(row["exam_id"], row["item_id"])] = (row.get("problem") or row["item_id"], k, groups)
    counts = defaultdict(lambda: {"problems": set(), "parts": 0, "words": 0})
    for (exam, _), (problem, k, groups) in parts.items():
        for key in groups | {exam.split("_")[0]}:
            counts[key]["problems"].add((exam, problem))
            counts[key]["parts"] += 1
            counts[key]["words"] += k in ("explanation", "choice")
    return counts


def footer(runs: int) -> str:
    return (f"{runs} runs, both configurations at the same time on the same servers · graded by DeepSeek V4.1 Flash · "
            "the converted problems are not yet reviewed against the original exams")


def score_chart(rows: dict, counts: dict, runs: int) -> None:
    """Each model's score without and with the excerpts on the first groups: a dumbbell from the hollow dot (without)
    to the filled one (with), one panel per model."""
    groups = GROUPS[:SCORE_GROUPS]
    labels = [f"{label} · {counts[group]['parts']} questions" for _, group, label in groups]
    ys, headers, y = [], [], 0.0
    for header, _, _ in groups:  # a header takes a row of its own, above its group
        if header:
            y += 0.3
            headers.append((header, y))
            y += 0.7
        ys.append(y)
        y += 1
    fig, axes = plt.subplots(2, 2, sharex=True, sharey=True, figsize=(13, 0.42 * y * 2 + 3.9))
    for ax, model in zip(axes.flat, MODELS):
        for y, (_, group, _) in zip(ys, groups):
            row = rows[(model, group)]
            before, after = float(row["without"]), float(row["with"])
            color = DIVERGING[1] if after < before else SECONDARY if group == "all exams" else BLUE
            ax.plot([before, after], [y, y], color=color, linewidth=2.5, solid_capstyle="round", zorder=2)
            ax.scatter([before], [y], s=110, facecolor=SURFACE, edgecolor=color, linewidth=2, zorder=3)
            ax.scatter([after], [y], s=55, color=color, edgecolor=SURFACE, linewidth=1, zorder=4)
            # the smaller score is labelled on the left, the larger on the right, so that the labels never overlap
            for value, ink in ((before, SECONDARY), (after, INK)):
                left = value < max(before, after) or (before == after and ink == SECONDARY)
                ax.text(value - 5 if left else value + 5, y, f"{value:.1f}", ha="right" if left else "left",
                        va="center", fontsize=NUMBER, color=ink)
        ax.set_title(display(model), fontsize=LABEL, color=INK, loc="left", pad=8, fontweight="bold")
        ax.set_xlim(-14, 114)
        ax.set_xticks(range(0, 101, 25))
        ax.xaxis.grid(True, color=GRID, linewidth=1)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0, 0].set_yticks(ys, labels)
    axes[0, 0].set_ylim(ys[-1] + 0.6, -0.6)
    for ax in axes[1]:
        ax.set_xlabel("score, % of the maximum points")
    for ax in axes[:, 0]:  # the headers of the row groups, written above the labels of the left panels
        for header, y in headers:
            ax.annotate(header, xy=(0, y), xycoords=("axes fraction", "data"), xytext=(-8, 0),
                        textcoords="offset points", ha="right", va="center", fontsize=LABEL, color=INK,
                        fontweight="bold")
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=size, markerfacecolor=face,
                          markeredgecolor=MUTED, markeredgewidth=width)
               for size, face, width in ((10, SURFACE, 2), (7, MUTED, 0))]  # as the dots are drawn
    fig.legend(handles, ["hollow dot, grey number: score without RAG",
                         "filled dot, black number: score with RAG"], ncol=2, frameon=False,
               fontsize=LABEL, loc="upper left", bbox_to_anchor=(0.005, 1 - 1.05 / fig.get_figheight()))
    frame(fig, "Scores without and with RAG (five passages of course material), by question type",
          f"Each model's score on the same 241 questions, over {runs} runs. A line from the hollow to the filled dot is "
          "the change with RAG, in red where the score is lower with it.", footer(runs), top=1.95, bottom=1.0, left=0.3, right=0.98)
    fig.subplots_adjust(hspace=0.35, wspace=0.12)
    fig.savefig(OUT / "rag_scores.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def signed(value: float) -> str:
    """+1.2, -0.3, or 0.0 for a value that rounds to zero (so that an interval ending there reads as reaching zero)."""
    return f"{value:+.1f}" if round(value, 1) else "0.0"


def heat_cells(ax: plt.Axes, cmap, bound: float, cells: list) -> None:
    """Draws the cells (y, x, row of rag_compare.csv): the change, its interval below it, a frame if the interval
    excludes zero."""
    for y, x, row in cells:
        value, low, high = row["difference"], row["low"], row["high"]
        fill = cmap((value + bound) / (2 * bound))
        clear = low > 0 or high < 0
        ax.add_patch(Rectangle((x - 0.48, y - 0.46), 0.96, 0.92, facecolor=fill, edgecolor="none", zorder=1))
        ink = ink_for(fill)
        ax.text(x, y - 0.14, signed(value), ha="center", va="center", fontsize=NUMBER + 1,
                color=ink, fontweight="bold" if clear else "normal", zorder=3)
        ax.text(x, y + 0.24, f"{signed(low)} to {signed(high)}", ha="center", va="center", fontsize=SMALL + 1, color=ink,
                zorder=3)
        if clear:
            ax.add_patch(Rectangle((x - 0.44, y - 0.42), 0.88, 0.84, fill=False, edgecolor=INK, linewidth=1.6,
                                   zorder=4))


def heat_axes(ax: plt.Axes, rows_y: list, labels: list) -> None:
    ax.set_xlim(-0.5, len(MODELS) - 0.5)
    ax.xaxis.tick_top()
    ax.set_xticks(range(len(MODELS)), [display(m).replace(" ", "\n", 1) for m in MODELS], fontsize=LABEL)
    ax.set_yticks(rows_y, labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)


def group_chart(rows: dict, counts: dict, runs: int) -> None:
    """The change per group and model, with the interval in each cell; the groups under their headers."""
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    bound = 30.0
    y, rows_y, labels, headers, cells = 0.0, [], [], [], []
    for header, group, label in GROUPS:
        if header:
            y += 0.45
            headers.append((header, y))
            y += 0.55
        rows_y.append(y)
        labels.append(f"{label} · {counts[group]['parts']} questions")
        cells += [(y, x, rows[(model, group)]) for x, model in enumerate(MODELS)]
        y += 1
    fig, ax = plt.subplots(figsize=(13, 0.62 * y + 3.2))
    heat_cells(ax, cmap, bound, cells)
    heat_axes(ax, rows_y, labels)
    ax.set_ylim(y - 0.5, -0.6)
    for header, hy in headers:
        ax.annotate(header, xy=(0, hy), xycoords=("axes fraction", "data"), xytext=(-8, 0),
                    textcoords="offset points", ha="right", va="center", fontsize=LABEL, color=INK,
                    fontweight="bold")
    frame(fig, "Change in score with RAG (five passages of course material), by question type and by figure",
          f"Score with RAG minus score without, in percentage points, over {runs} runs, and below it the 95% "
          f"interval from resampling the {len(counts['all exams']['problems'])} exam problems.\nBlue: higher with "
          "RAG; red: lower. Framed and bold: the interval excludes zero (each cell "
          "on its own, without correction for the number of cells).", footer(runs), top=2.3, bottom=0.6, left=0.36, right=0.99)
    fig.savefig(OUT / "rag_by_group.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def exam_chart(rows: dict, exams: list[str], counts: dict, runs: int) -> None:
    values = np.array([[rows[(model, exam)]["difference"] for model in MODELS] for exam in exams])
    order = np.argsort(-values.mean(axis=1))
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    bound = max(30.0, float(np.ceil(np.abs(values).max() / 10) * 10))
    cells, labels = [], []
    for y, k in enumerate(order):
        c = counts[exams[k]]
        labels.append(f"{COURSES[exams[k]]}\n{c['parts']} questions, {len(c['problems'])} problems, "
                      f"{c['words']} in words or choices")
        cells += [(y, x, rows[(model, exams[k])]) for x, model in enumerate(MODELS)]
    fig, ax = plt.subplots(figsize=(15, 0.62 * len(exams) + 3.4))
    heat_cells(ax, cmap, bound, cells)
    heat_axes(ax, list(range(len(exams))), labels)
    ax.set_ylim(len(exams) - 0.5, -0.6)
    frame(fig, "Change in score per exam with RAG (five passages of course material)",
          f"Score with RAG minus score without, in percentage points, over {runs} runs, and below it the 95% "
          "interval. Blue: higher with RAG; red: lower.\nFramed and bold: the interval excludes zero. "
          "Exams sorted by the mean change of the four models. In words or choices: explanations and multiple-choice "
          "questions.", footer(runs), top=2.0, bottom=0.6, left=0.3, right=0.99)
    fig.savefig(OUT / "rag_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    with (results / "rag_compare.csv").open(encoding="utf-8") as f:
        rows = {(row["model"], row["parts"]): row | {k: float(row[k]) for k in ("difference", "low", "high")}
                for row in csv.DictReader(f)}
    runs = int(next(iter(rows.values()))["runs"])
    counts = bench(results)
    exams = sorted(c for c in counts if c in COURSES)
    OUT.mkdir(parents=True, exist_ok=True)
    style()
    score_chart(rows, counts, runs)
    group_chart(rows, counts, runs)
    exam_chart(rows, exams, counts, runs)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
