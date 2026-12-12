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
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.patches import Patch, Rectangle

from analysis import (
    BLUE,
    COURSES,
    GRID,
    INK,
    LABEL,
    MUTED,
    NUMBER,
    SECONDARY,
    SMALL,
    SURFACE,
    frame,
    style,
)

OUT = ROOT / "docs/results/figures/rag-full"
MODELS = ("DeepSeek V4.1 Flash 1017", "Qwen 3.6 35B", "Gemma 4 31B", "Apertus v1.5 70B")
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]  # as in the chart per exam of correct-v3
# the groups of rag_compare.csv in the order of the charts: (header above the group, "" for a gap without a header,
# or None; group; label)
GROUPS = [("Figure in the prompt", "no figures in the question", "Without a figure"),
          (None, "figures in the question", "With a figure"),
          ("", "all exams", "All questions"),
          ("Question type", "explanation", "Explanation"),
          (None, "choice", "Multiple choice or true/false"),
          (None, "derivation", "Calculation"),
          (None, "drawing", "Drawing"),
          ("Explanations, by figure in the prompt", "explanation, no figures in the question", "Without a figure"),
          (None, "explanation, figures in the question", "With a figure"),
          ("Calculations, by figure in the prompt", "derivation, no figures in the question", "Without a figure"),
          (None, "derivation, figures in the question", "With a figure")]
SCORE_GROUPS = 7  # the before-and-after chart shows the first seven: figures or not, all parts, the four kinds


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


def score_chart(rows: dict, counts: dict) -> None:
    """Each model's score without and with the excerpts on the first groups: a dumbbell from the hollow dot (without)
    to the filled one (with), one panel per model."""
    groups = GROUPS[:SCORE_GROUPS]
    labels = [f"{label} · {counts[group]['parts']} questions" for _, group, label in groups]
    ys, headers, y = [], [], 0.0
    for header, _, _ in groups:  # a header takes a row of its own, above its group
        if header == "":  # a small gap
            y += 0.35
        elif header:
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
    handles.append(plt.Line2D([], [], color=DIVERGING[1], linewidth=2.5))
    fig.legend(handles, ["Without RAG (grey number)", "With RAG (black number)", "Lower with RAG"], ncol=3,
               frameon=False, fontsize=LABEL, loc="upper left", bbox_to_anchor=(0.005, 1 - 0.62 / fig.get_figheight()))
    frame(fig, "Gemma and Apertus gained most on explanations and on questions without a figure", "", "", top=1.6,
          bottom=0.7, left=0.3, right=0.98)
    fig.subplots_adjust(hspace=0.35, wspace=0.12)
    fig.savefig(OUT / "rag_scores.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def signed(value: float) -> str:
    """+1.2, −0.3, or 0.0 for a value that rounds to zero (so that an interval ending there reads as reaching zero)."""
    return f"{value:+.1f}".replace("-", "−") if round(value, 1) else "0.0"


def luminance(color) -> float:
    """Relative luminance (WCAG 2)."""
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in to_rgb(color)]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def ink_on(fill) -> str:
    """White or ink, whichever contrasts more with the fill (analysis.ink_for's threshold leaves white text on some
    mid-blue cells below 4.5:1)."""
    lum = luminance(fill)
    return "white" if 1.05 / (lum + 0.05) >= (lum + 0.05) / (luminance(INK) + 0.05) else INK


def outline_key(fig: plt.Figure) -> None:
    """The legend of the frames, where the other charts have theirs."""
    fig.legend([Patch(facecolor="none", edgecolor=INK, linewidth=1.6)], ["Framed and bold: the 95% CI excludes zero"],
               frameon=False, fontsize=LABEL, loc="upper left", handlelength=1.6, handleheight=1.1,
               bbox_to_anchor=(0.005, 1 - 0.62 / fig.get_figheight()))


def heat_cells(ax: plt.Axes, cmap, bound: float, cells: list) -> None:
    """Draws the cells (y, x, row of rag_compare.csv): the change, its interval below it, a frame if the interval
    excludes zero."""
    for y, x, row in cells:
        value, low, high = row["difference"], row["low"], row["high"]
        fill = cmap((value + bound) / (2 * bound))
        clear = low > 0 or high < 0
        ax.add_patch(Rectangle((x - 0.48, y - 0.46), 0.96, 0.92, facecolor=fill, edgecolor="none", zorder=1))
        ink = ink_on(fill)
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


def group_chart(rows: dict, counts: dict) -> None:
    """The change per group and model, with the interval in each cell; the groups under their headers."""
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    bound = 30.0
    y, rows_y, labels, headers, cells = 0.0, [], [], [], []
    for header, group, label in GROUPS:
        if header == "":  # a small gap
            y += 0.35
        elif header:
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
    outline_key(fig)
    frame(fig, "RAG gains were clearest on questions without figures in the prompt", "", "", top=1.45, bottom=0.3,
          left=0.36, right=0.99)
    fig.savefig(OUT / "rag_by_group.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def exam_chart(rows: dict, exams: list[str], counts: dict) -> None:
    values = np.array([[rows[(model, exam)]["difference"] for model in MODELS] for exam in exams])
    order = np.argsort(-values.mean(axis=1))
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    bound = max(30.0, float(np.ceil(np.abs(values).max() / 10) * 10))
    cells, labels = [], []
    for y, k in enumerate(order):
        c = counts[exams[k]]
        labels.append(f"{COURSES[exams[k]]}\n{c['parts']} questions ({c['words']} explanation or choice), "
                      f"{len(c['problems'])} problems")
        cells += [(y, x, rows[(model, exams[k])]) for x, model in enumerate(MODELS)]
    fig, ax = plt.subplots(figsize=(13, 0.62 * len(exams) + 3.4))
    heat_cells(ax, cmap, bound, cells)
    heat_axes(ax, list(range(len(exams))), labels)
    ax.set_ylim(len(exams) - 0.5, -0.6)
    outline_key(fig)
    frame(fig, "Score change by exam with RAG (pp)", "", "", top=1.45, bottom=0.3, left=0.35, right=0.99)
    fig.savefig(OUT / "rag_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    with (results / "rag_compare.csv").open(encoding="utf-8") as f:
        rows = {(row["model"], row["parts"]): row | {k: float(row[k]) for k in ("difference", "low", "high")}
                for row in csv.DictReader(f)}
    counts = bench(results)
    exams = sorted(c for c in counts if c in COURSES)
    OUT.mkdir(parents=True, exist_ok=True)
    style()
    score_chart(rows, counts)
    group_chart(rows, counts)
    exam_chart(rows, exams, counts)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
