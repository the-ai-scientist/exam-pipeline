"""The charts of the full RAG run (docs/results/rag-full.md), drawn from the comparison's CSV.

    uv run python runs/2026-11-28_rag_full_figures.py results/rag-full

Reads <results>/rag_compare.csv, which runs/2026-11-26_rag_pilot_compare.py writes, and the report's items.csv for the
number of problems and parts of each exam, and draws
- rag_scores.png: each model's score without and with the excerpts, on all parts and on the parts of each kind of
  question;
- rag_by_type.png: each model's change in score with the excerpts, on all parts and on the parts of each kind of
  question, with the 95% paired bootstrap interval over the problems;
- rag_by_exam.png: the change per exam and model, framed where the interval excludes zero.
Both go into docs/results/figures/rag-full/. No exam text.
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
    ORANGE,
    SECONDARY,
    SMALL,
    SURFACE,
    frame,
    ink_for,
    style,
)

OUT = ROOT / "docs/results/figures/rag-full"
MODELS = ("DeepSeek V4.1 Flash 1017", "Qwen 3.6 35B", "Gemma 4 31B", "Apertus v1.5 70B")
GROUPS = (("all exams", SECONDARY), ("explanation or choice", BLUE), ("derivation", ORANGE))
# the courses as docs/results/rag-full.md names them
COURSES = {"baustatik-i": "Baustatik I", "baustatik-ii": "Baustatik II",
           "geodaetische-messtechnik": "Geodätische Messtechnik", "geologie-und-petrographie": "Geologie und Petrographie",
           "grundbau": "Grundbau", "hydraulik": "Hydraulik", "hydrology": "Hydrology",
           "stahlbeton-i-ii": "Stahlbeton I und II", "verkehrsplanung-verkehr-i": "Verkehrsplanung",
           "wasserbau": "Wasserbau"}
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]  # as in the chart per exam of correct-v3


def answer_type(types: set) -> str:
    """As runs/2026-11-26_rag_pilot_compare.py groups the answer types of the question database."""
    if "derivation" in types:
        return "derivation"
    return "explanation or choice" if types <= {"explanation", "choice"} else "drawing"


def bench(results: Path) -> dict:
    """Per exam (course id) and over all: problems, parts, and parts of each kind, from the report's items."""
    report = next((results / "_reports").glob("*~bare+continue"))
    parts = {}
    with (report / "items.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            parts[(row["exam_id"], row["item_id"])] = (row.get("problem") or row["item_id"],
                                                       answer_type(set(row["answer_type"].split("+"))))
    counts = defaultdict(lambda: {"problems": set(), "parts": 0, "kinds": defaultdict(int),
                                  "kind problems": defaultdict(set)})
    for (exam, _), (problem, kind) in parts.items():
        for key in (exam.split("_")[0], "all"):
            c = counts[key]
            c["problems"].add((exam, problem))
            c["parts"] += 1
            c["kinds"][kind] += 1
            c["kind problems"][kind].add((exam, problem))
    return counts


def footer(runs: int) -> str:
    return (f"{runs} runs, with and without excerpts answered at the same time · graded by DeepSeek V4.1 Flash 1017 · "
            "the exam problems are unreviewed drafts")


def type_chart(rows: dict, counts: dict, runs: int) -> None:
    every = counts["all"]
    labels = {"all exams": f"all {every['parts']} parts",
              "explanation or choice": f"{every['kinds']['explanation or choice']} parts in words (explanation or choice)",
              "derivation": f"{every['kinds']['derivation']} calculations (derivation)"}
    fig, ax = plt.subplots(figsize=(12.5, 0.4 * len(MODELS) * len(GROUPS) + 3.5))
    step = 0.27
    for m, model in enumerate(MODELS):
        if m:
            ax.axhline(m - 0.5, color=GRID, linewidth=1, zorder=0)
        for g, (group, color) in enumerate(GROUPS):
            row = rows[(model, group)]
            y = m + (g - 1) * step
            ax.plot([row["low"], row["high"]], [y, y], color=color, linewidth=2, solid_capstyle="round", zorder=2)
            ax.scatter([row["difference"]], [y], s=70, color=color, edgecolor=SURFACE, linewidth=1.8, zorder=3)
            ax.text(35.5, y, f"{row['difference']:+.1f}  [{row['low']:+.1f}, {row['high']:+.1f}]", va="center",
                    fontsize=NUMBER, color=SECONDARY)
    ax.text(35.5, -0.52, "change [95% interval]", va="center", fontsize=SMALL, color=SECONDARY)
    ax.axvline(0, color=INK, linewidth=1, zorder=1)
    ax.set_yticks(range(len(MODELS)), MODELS)
    ax.set_ylim(len(MODELS) - 0.5, -0.65)
    ax.set_xlim(-12, 34)
    ax.set_xticks(range(-10, 31, 10))
    ax.set_xlabel("change in score with the excerpts, percentage points")
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=color, linewidth=2)
               for _, color in GROUPS]
    fig.legend(handles, [labels[group] for group, _ in GROUPS], ncol=3, frameon=False, fontsize=LABEL,
               loc="upper left", bbox_to_anchor=(0.005, 1 - 1.62 / fig.get_figheight()))
    words, calc = (len(every["kind problems"][k]) for k in ("explanation or choice", "derivation"))
    frame(fig, "Change in score with five excerpts of course material, by kind of question",
          f"Dot: score with the excerpts minus score without, over {runs} runs. Line: 95% interval from resampling "
          f"the {len(every['problems'])} exam\nproblems ({words} of them contain parts in words, {calc} contain "
          f"calculations). The {every['kinds']['drawing']} drawings count only in \"all parts\".", footer(runs), top=2.05, bottom=0.95, left=0.2, right=0.76)
    fig.savefig(OUT / "rag_by_type.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def score_chart(rows: dict, counts: dict, runs: int) -> None:
    """Each model's score without and with the excerpts, one panel per group of parts: a dumbbell from the hollow dot
    (without) to the filled one (with), in the group's color as in rag_by_type.png."""
    every = counts["all"]
    titles = {"all exams": f"All {every['parts']} parts",
              "explanation or choice": f"{every['kinds']['explanation or choice']} parts in words",
              "derivation": f"{every['kinds']['derivation']} calculations"}
    fig, axes = plt.subplots(1, len(GROUPS), sharey=True, figsize=(13, 0.62 * len(MODELS) + 3.9))
    for ax, (group, color) in zip(axes, GROUPS):
        for y, model in enumerate(MODELS):
            row = rows[(model, group)]
            before, after = float(row["without"]), float(row["with"])
            ax.plot([before, after], [y, y], color=color, linewidth=2.5, solid_capstyle="round", zorder=2)
            ax.scatter([before], [y], s=110, facecolor=SURFACE, edgecolor=color, linewidth=2, zorder=3)
            ax.scatter([after], [y], s=55, color=color, edgecolor=SURFACE, linewidth=1, zorder=4)
            # the smaller score is labelled on the left, the larger on the right, so that the labels never overlap
            for value, ink in ((before, SECONDARY), (after, INK)):
                left = value < max(before, after) or (before == after and ink == SECONDARY)
                ax.text(value - 5 if left else value + 5, y, f"{value:.1f}", ha="right" if left else "left",
                        va="center", fontsize=NUMBER, color=ink)
        ax.set_title(titles[group], fontsize=LABEL, color=INK, loc="left", pad=10)
        ax.set_xlim(-14, 114)
        ax.set_xticks(range(0, 101, 25))
        ax.xaxis.grid(True, color=GRID, linewidth=1)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(range(len(MODELS)), MODELS)
    axes[0].set_ylim(len(MODELS) - 0.5, -0.5)
    axes[1].set_xlabel("score, % of the maximum points")
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=size, markerfacecolor=face,
                          markeredgecolor=MUTED, markeredgewidth=width)
               for size, face, width in ((10, SURFACE, 2), (7, MUTED, 0))]  # as the dots are drawn
    fig.legend(handles, ["without the excerpts", "with the excerpts"], ncol=2, frameon=False, fontsize=LABEL,
               loc="upper left", bbox_to_anchor=(0.005, 1 - 1.05 / fig.get_figheight()))
    frame(fig, "Scores without and with five excerpts of course material, by kind of question",
          f"Each model's score on the same parts, over {runs} runs. The {every['kinds']['drawing']} parts that ask "
          "for a drawing count only in \"all parts\".", footer(runs), top=1.95, bottom=1.0, left=0.17, right=0.98)
    fig.savefig(OUT / "rag_scores.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def exam_chart(rows: dict, exams: list[str], counts: dict, runs: int) -> None:
    values = np.array([[rows[(model, exam)]["difference"] for model in MODELS] for exam in exams])
    clear = np.array([[rows[(model, exam)]["low"] > 0 or rows[(model, exam)]["high"] < 0 for model in MODELS]
                      for exam in exams])  # the 95% interval excludes zero
    order = np.argsort(-values.mean(axis=1))
    values, clear = values[order], clear[order]
    labels = []
    for k in order:
        c = counts[exams[k]]
        labels.append(f"{COURSES[exams[k]]} · {len(c['problems'])} problems · "
                      f"{c['kinds']['explanation or choice']} of {c['parts']} parts in words")
    bound = max(30.0, float(np.ceil(np.abs(values).max() / 10) * 10))
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    fig, ax = plt.subplots(figsize=(13, 0.52 * len(exams) + 3.6))
    ax.imshow(values, cmap=cmap, vmin=-bound, vmax=bound, aspect="auto")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            fill = cmap((values[i, j] + bound) / (2 * bound))
            ax.text(j, i, f"{values[i, j]:+.1f}" if values[i, j] else "0.0", ha="center", va="center",
                    fontsize=NUMBER, color=ink_for(fill), fontweight="bold" if clear[i, j] else "normal")
            if clear[i, j]:
                ax.add_patch(Rectangle((j - 0.44, i - 0.38), 0.88, 0.76, fill=False, edgecolor=INK, linewidth=1.6,
                                       zorder=3))
    ax.xaxis.tick_top()
    ax.set_xticks(range(len(MODELS)), [m.replace(" ", "\n", 1) for m in MODELS], fontsize=LABEL)
    ax.set_yticks(range(len(labels)), labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(MODELS)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(labels)), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2.5)
    ax.tick_params(which="minor", length=0)
    frame(fig, "Change in score per exam with five excerpts of course material",
          f"Score with the excerpts minus score without, in percentage points, over {runs} runs. Blue: higher with "
          "the excerpts; red: lower.\nFramed and bold: the 95% interval excludes zero. Exams sorted by the mean change "
          "of the four models. \"In words\": explanation or choice.", footer(runs), top=2.35, bottom=0.6, left=0.4,
          right=0.99)
    fig.savefig(OUT / "rag_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    with (results / "rag_compare.csv").open(encoding="utf-8") as f:
        rows = {(row["model"], row["parts"]): row | {k: float(row[k]) for k in ("difference", "low", "high")}
                for row in csv.DictReader(f)}
    runs = int(next(iter(rows.values()))["runs"])
    counts = bench(results)
    exams = sorted(c for c in counts if c != "all")
    OUT.mkdir(parents=True, exist_ok=True)
    style()
    score_chart(rows, counts, runs)
    type_chart(rows, counts, runs)
    exam_chart(rows, exams, counts, runs)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
