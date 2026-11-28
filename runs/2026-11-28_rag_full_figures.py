"""The charts of the full RAG run (docs/results/rag-full.md), drawn from the comparison's CSV.

    uv run python runs/2026-11-28_rag_full_figures.py results/rag-full

Reads <results>/rag_compare.csv, which runs/2026-11-26_rag_pilot_compare.py writes, and draws
- rag_by_type.png: each model's difference in score with and without excerpts, on all parts and on the parts of each
  answer type, with the 95% paired bootstrap interval over the problems;
- rag_by_exam.png: the difference per exam and model.
Both go into docs/results/figures/rag-full/. No exam text.
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

from analysis import (
    BLUE,
    GRID,
    INK,
    LABEL,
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
GROUPS = (("all exams", "all 241 parts", SECONDARY), ("explanation or choice", "parts answered in words or by a choice",
                                                      BLUE), ("derivation", "parts with a calculation", ORANGE))
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]  # as in the chart per exam of correct-v3
FOOTER = ("3 runs per arm, answered at the same time · bare+continue with and without 5 excerpts · graded by DeepSeek "
          "V4.1 Flash 1017 with the figures · problems are unreviewed drafts")


def course_name(course: str) -> str:
    """The course's name and the exam's session, from the question database."""
    meta_path = next((ROOT / "problemdb/data" / course).glob("*/exam.json"))
    meta = json.loads(meta_path.read_text())
    session = meta_path.parent.name
    year, term = session.split("_") if "_" in session else (session, "")
    if term:
        return f"{meta['course']} · {term.upper()} {year}"
    return f"{meta['course']} · {session.replace('-', ' ').capitalize()}"  # an exam without a date: "Beispiel 5"


def type_chart(rows: dict) -> None:
    fig, ax = plt.subplots(figsize=(12.5, 0.95 * len(MODELS) * len(GROUPS) * 0.42 + 3.6))
    step = 0.27
    for m, model in enumerate(MODELS):
        for g, (group, _, color) in enumerate(GROUPS):
            row = rows[(model, group)]
            y = m + (g - 1) * step
            ax.plot([row["low"], row["high"]], [y, y], color=color, linewidth=2, solid_capstyle="round", zorder=2)
            ax.scatter([row["difference"]], [y], s=70, color=color, edgecolor=SURFACE, linewidth=1.8, zorder=3)
            ax.text(35.5, y, f"{row['difference']:+.1f}  [{row['low']:+.1f}, {row['high']:+.1f}]", va="center",
                    fontsize=NUMBER, color=SECONDARY)
    ax.text(35.5, -0.72, "with − without [95% interval]", va="center", fontsize=SMALL, color=SECONDARY)
    ax.axvline(0, color=INK, linewidth=1, zorder=1)
    ax.set_yticks(range(len(MODELS)), MODELS)
    ax.set_ylim(len(MODELS) - 0.5, -0.95)
    ax.set_xlim(-12, 34)
    ax.set_xticks(range(-10, 31, 10))
    ax.set_xlabel("change in score with the excerpts, points of 100")
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=color, linewidth=2)
               for _, _, color in GROUPS]
    fig.legend(handles, [label for _, label, _ in GROUPS], ncol=3, frameon=False, fontsize=LABEL, loc="upper left",
               bbox_to_anchor=(0.005, 1 - 1.7 / fig.get_figheight()))
    frame(fig, "Change in score with five excerpts of course material, by answer type",
          "Each model's score with the excerpts minus its score without, over three runs, on the same parts. The "
          "interval comes from\nresampling the problems (86 in all, 61 with parts in words or by a choice, 34 with "
          "calculations); it does not show the variation between runs.\nThe 19 parts that ask for a drawing count "
          "in all parts but have no row of their own.", FOOTER, top=2.45, bottom=0.95, left=0.2,
          right=0.76)
    fig.savefig(OUT / "rag_by_type.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def exam_chart(rows: dict, exams: list[str], problems: dict) -> None:
    values = np.array([[rows[(model, exam)]["difference"] for model in MODELS] for exam in exams])
    clear = np.array([[rows[(model, exam)]["low"] > 0 or rows[(model, exam)]["high"] < 0 for model in MODELS]
                      for exam in exams])  # the 95% interval excludes zero
    order = np.argsort(-values.mean(axis=1))
    values, clear = values[order], clear[order]
    labels = [f"{course_name(exams[k])} · {problems[exams[k]]} problems" for k in order]
    bound = max(30.0, float(np.ceil(np.abs(values).max() / 10) * 10))
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    fig, ax = plt.subplots(figsize=(12.5, 0.52 * len(exams) + 3.6))
    ax.imshow(values, cmap=cmap, vmin=-bound, vmax=bound, aspect="auto")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            fill = cmap((values[i, j] + bound) / (2 * bound))
            ax.text(j, i, f"{values[i, j]:+.1f}" if values[i, j] else "0.0", ha="center", va="center",
                    fontsize=NUMBER, color=ink_for(fill), fontweight="bold" if clear[i, j] else "normal")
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
          "Score with the excerpts minus score without, over three runs, in points of 100. Blue: higher with the "
          "excerpts; red: lower.\nBold: the 95% interval over the problems excludes zero. Rows sorted by the mean "
          "change. Most exams have 3 to 5 problems.", FOOTER, top=2.35, bottom=0.6, left=0.36, right=0.99)
    fig.savefig(OUT / "rag_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    with (results / "rag_compare.csv").open(encoding="utf-8") as f:
        rows = {(row["model"], row["parts"]): row | {k: float(row[k]) for k in ("difference", "low", "high")}
                for row in csv.DictReader(f)}
    groups = {group for group, _, _ in GROUPS}
    exams = sorted({parts for _, parts in rows if parts not in groups and parts != "drawing"})
    problems: dict[str, set] = {exam: set() for exam in exams}
    report = next((results / "_reports").glob("*~bare+continue"))
    with (report / "items.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            course = row["exam_id"].split("_")[0]
            if course in problems:
                problems[course].add(row.get("problem") or row["item_id"])
    problems = {exam: len(found) for exam, found in problems.items()}
    OUT.mkdir(parents=True, exist_ok=True)
    style()
    type_chart(rows)
    exam_chart(rows, exams, problems)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
