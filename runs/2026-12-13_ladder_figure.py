"""Where each model ends up: its score with one request, with the timeout continuation, and with its best harness.

    uv run python runs/2026-12-13_ladder_figure.py

Draws docs/results/figures/2x2/ladder (PNG and PDF), in the design of runs/2026-12-10_readme_figures.py. Sends no
request and reads no result file: the scores are those published in docs/results/combined.md (table "Every
configuration on the 241 questions") and docs/results/continuation.md, since the result files are not in the
repository.

The continuation and best-harness scores come from the combined experiment (runs 1 to 3). The single-request score
is the continuation score minus the gain of the continuation measured on 14 November on the same answers, so that
all three points rest on the combined experiment's answers. No exam text.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from analysis import BLUE, GRID, INK, LABEL, MUTED, NUMBER, SECONDARY, SURFACE, frame, style

PURPLE = "#6a4ce2"  # the colour of "+ RAG + corrector" in the README's harness chart
# model: continuation score, gain of the continuation, best score, best harness
SCORES = {
    "DeepSeek V4.1 Flash": (83.6, 14.9, 88.3, "RAG + corrector"),
    "Qwen 3.6 35B": (66.3, 4.6, 71.4, "RAG + corrector"),
    "Gemma 4 31B": (27.9, 0.1, 34.5, "corrector"),
    "Apertus v1.5 70B": (18.1, 0.1, 21.4, "RAG + corrector"),
}
STEPS = (("one request", MUTED), ("+ timeout continuation", BLUE), ("best harness", PURPLE))


def main() -> None:
    style()
    plt.rcParams["pdf.fonttype"] = 42  # text in the PDF stays text
    fig, ax = plt.subplots(figsize=(10.5, 6.1))
    for y, (model, (continued, gain, best, harness)) in enumerate(SCORES.items()):
        points = (continued - gain, continued, best)
        ax.plot([points[0], points[2]], [y, y], color=GRID, linewidth=6, solid_capstyle="round", zorder=1)
        for x, (_, color) in zip(points, STEPS):
            ax.scatter([x], [y], s=150, color=color, edgecolor=SURFACE, linewidth=1.5, zorder=3)
        ax.annotate(f"{points[0]:.0f}", xy=(points[0], y), xytext=(-12, 0), textcoords="offset points",
                    ha="right", va="center", fontsize=NUMBER + 2, color=SECONDARY)
        ax.annotate(f"{best:.0f}  ({harness})", xy=(best, y), xytext=(12, 0), textcoords="offset points",
                    ha="left", va="center", fontsize=NUMBER + 2, color=INK)
    ax.set_yticks(range(len(SCORES)), list(SCORES), fontsize=LABEL + 3, color=INK)
    ax.set_ylim(len(SCORES) - 0.5, -0.6)
    ax.set_xlim(0, 115)
    ax.set_xticks(range(0, 101, 20))
    ax.spines["bottom"].set_bounds(0, 100)
    ax.set_xlabel("Exam score (% of the points)", fontsize=LABEL + 2, color=INK, labelpad=8)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", labelsize=LABEL + 1)
    ax.grid(axis="x", color=GRID, linewidth=1)
    ax.grid(axis="y", visible=False)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    frame(fig, "With the best harness, every model scores higher than with one request",
          "Score on 241 questions from 10 exams. The best harness adds RAG and a corrector to the\n"
          "timeout continuation, or only the corrector for Gemma.",
          "Graded by DeepSeek V4.1 Flash. Continuation and best harness: runs 1 to 3 of the combined experiment.\n"
          "One request: the continuation score minus the continuation's gain, measured on 14 November.\n"
          "For Gemma and Apertus the continuation changes almost nothing, so their first two dots overlap.",
          top=1.75, bottom=1.75, left=0.22, right=0.97, footer_size=LABEL)
    fig.legend(handles=[Line2D([], [], linestyle="none", marker="o", markersize=11, color=color,
                               markeredgecolor=SURFACE) for _, color in STEPS],
               labels=[label for label, _ in STEPS], loc="upper left", bbox_to_anchor=(0.01, 1 - 1.3 / 6.1),
               ncol=3, frameon=False, fontsize=LABEL + 1, borderpad=0, borderaxespad=0, handletextpad=0.4,
               columnspacing=1.8)
    path = ROOT / "docs/results/figures/2x2/ladder"
    for suffix in ("png", "pdf"):
        fig.savefig(path.with_suffix(f".{suffix}"), dpi=200, bbox_inches="tight")
    print(f"-> {path.with_suffix('.png')}")


if __name__ == "__main__":
    main()
