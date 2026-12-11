"""The two charts of the README, both on the 241 parts of the ten exams, in the same design.

    uv run python runs/2026-12-10_readme_figures.py

Reads the tables that the experiments' own scripts write, and sends no request:
- results/harness-1/rerun-compare-without-physik-bauing/scores.csv, from
  runs/2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing: each model's score with the first request
  alone and with the continuation, on the same answers, with the paired 95% interval of the difference;
- results/2x2/scores.csv and effects.csv, from runs/2026-12-10_2x2.py: the four configurations of the corrector and
  RAG, all with the continuation, and the change of each against the continuation only.
Draws, as PNG and PDF,
- docs/results/figures/harness-1/continuation_change: each model's change in score with the continuation;
- docs/results/figures/2x2/harness_comparison: each model's change with RAG, the corrector or both.
DeepSeek V4.1 Flash is named without the "1017" of its later server name, as in the README. No exam text.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.transforms import blended_transform_factory

from analysis import BLUE, GRID, INK, LABEL, MUTED, NUMBER, ORANGE, SECONDARY, SURFACE, frame, style

CONTINUATION = ROOT / "results/harness-1/rerun-compare-without-physik-bauing/scores.csv"
TWO_BY_TWO = ROOT / "results/2x2"
MODELS = ("DeepSeek V4.1 Flash", "Qwen 3.6 35B", "Gemma 4 31B", "Apertus v1.5 70B")  # the harness experiments
# the configurations added to the continuation: effect in effects.csv, label, colour (validated as a set, all pairs;
# the aqua is below 3:1 contrast, which is why every row carries a text label)
CONFIGURATIONS = (("excerpts without corrector", "+ RAG", "#00b894"),
                  ("corrector without excerpts", "+ corrector", ORANGE),
                  ("both", "+ RAG + corrector", "#6a4ce2"))


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def name(model: str) -> str:
    return model.removesuffix(" 1017")


def interval(ax: plt.Axes, y: float, change: float, low: float, high: float, color: str, value: bool = True,
             size: float = 55) -> None:
    """A change with its interval: the line, the dot and, with value, the change right of the line."""
    ax.plot([low, high], [y, y], color=color, linewidth=3, solid_capstyle="round", zorder=2)
    ax.scatter([change], [y], s=size, color=color, edgecolor=SURFACE, linewidth=1, zorder=3)
    if value:
        ax.annotate(f"{change:+.1f}", xy=(high, y), xytext=(7, 0), textcoords="offset points", va="center",
                    fontsize=NUMBER, color=INK)


def axis(ax: plt.Axes, xlim: tuple, ticks: range, xlabel: str) -> None:
    ax.set_xlim(*xlim)
    ax.set_xticks(list(ticks))
    ax.spines["bottom"].set_bounds(xlim[0], ticks[-1])
    ax.axvline(0, color=MUTED, linewidth=1.5, zorder=1)
    ax.set_xlabel(xlabel, fontsize=LABEL, color=INK, labelpad=8)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, linewidth=1)
    ax.grid(axis="y", visible=False)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)


def save(fig: plt.Figure, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("png", "pdf"):
        fig.savefig(path.with_suffix(f".{suffix}"), dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"-> {path.with_suffix('.png')}")


def continuation_chart() -> None:
    """Only the changes: the scores before and after come from another night and prompt than those of the harness
    chart, so they would contradict its continuation-only scores."""
    rows = sorted((r for r in read(CONTINUATION) if r["parts"] == "all parts"), key=lambda r: -float(r["difference"]))
    fig, ax = plt.subplots(figsize=(10.5, 6.4))
    axis(ax, (-4, 44), range(0, 50, 10), "Change in exam score (percentage points)")
    ax.tick_params(axis="x", labelsize=LABEL + 1)
    ax.xaxis.label.set_fontsize(LABEL + 2)
    above = blended_transform_factory(ax.transData, ax.transAxes)  # x in points of score, y above the plot
    ax.text(0, 1.01, "No change", transform=above, ha="center", va="bottom", fontsize=LABEL, color=SECONDARY)
    column = ax.get_yaxis_transform()  # x as a share of the plot's width, y in rows
    ax.text(1.14, 1.01, "Change (pp)", transform=ax.transAxes, ha="right", va="bottom", fontsize=LABEL, color=SECONDARY)
    ax.axvline(0, color=SECONDARY, linewidth=1.2, zorder=1.5)  # darker than the grid: no change
    for y, r in enumerate(rows):
        change = float(r["difference"])
        interval(ax, y, change, float(r["difference_low"]), float(r["difference_high"]), BLUE, value=False, size=80)
        ax.text(1.14, y, f"{change:+.1f}", transform=column, ha="right", va="center", fontsize=NUMBER + 3, color=INK)
    flat = [y for y, r in enumerate(rows) if float(r["difference_high"]) < 2]  # Gemma and Apertus
    ax.text(3, sum(flat) / len(flat), "Gemma and Apertus: timed-out answers already contained text\n"
            "the grader could score, so continuing added almost nothing",
            ha="left", va="center", fontsize=LABEL, color=SECONDARY, linespacing=1.3)
    ax.set_yticks(range(len(rows)), [name(r["model"]) for r in rows], fontsize=LABEL + 3, color=INK)
    ax.set_ylim(len(rows) - 0.4, -0.6)
    runs = {name(r["model"]): r["runs"] for r in rows}
    one = [m.split()[0].split("-")[0] for m, n in runs.items() if n == "1"]  # Kimi, GLM, DeepSeek
    frame(fig, "One continuation of timed-out requests raised the scores of four of six models",
          "When a request reached its time limit, the model could continue it once to finish its answer.\n"
          "Each timed-out answer was scored as it was cut off and again after the continuation (241 questions, 10 exams).",
          f"{', '.join(one[:-1])} and {one[-1]}: one run; the other models: two runs · graded by DeepSeek V4.1 Flash",
          top=1.95, bottom=1.2, left=0.23, right=0.85, footer_size=LABEL)
    height = fig.get_figheight()
    fig.legend(handles=[Line2D([], [], linestyle="none", marker="o", markersize=9, color=BLUE,
                               markeredgecolor=SURFACE),
                        Line2D([], [], color=BLUE, linewidth=3, solid_capstyle="round")],
               labels=["change in score", "95% confidence interval"], loc="upper left",
               bbox_to_anchor=(0.01, 1 - 1.33 / height), ncol=2, frameon=False, fontsize=LABEL, borderpad=0,
               borderaxespad=0, handlelength=1.8, handletextpad=0.6, columnspacing=1.8)
    save(fig, ROOT / "docs/results/figures/harness-1/continuation_change")


def harness_chart() -> None:
    effects = {(r["model"], r["effect"]): r for r in read(TWO_BY_TWO / "effects.csv") if r["parts"] == "all exams"}
    scores = {r["model"]: r for r in read(TWO_BY_TWO / "scores.csv") if r["parts"] == "all exams"}
    models = [m for m in scores if name(m) in MODELS]
    fig, ax = plt.subplots(figsize=(9.5, 8.6))
    axis(ax, (-4, 12), range(-4, 13, 2), "Change in score against the continuation only, in percentage points")
    ticks, labels = [], []
    for m, model in enumerate(models):
        top = m * (len(CONFIGURATIONS) + 1.3)
        header = ax.text(-0.36, top - 0.9, name(model), transform=ax.get_yaxis_transform(), ha="left", va="center",
                         fontsize=LABEL + 1, color=INK, fontweight="bold")
        ax.annotate(f"{float(scores[model]['continue']):.1f}% with the continuation only", xy=(1, 0.5),
                    xycoords=header, xytext=(10, 0), textcoords="offset points", ha="left", va="center",
                    fontsize=NUMBER, color=SECONDARY, bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1})
        for k, (effect, label, color) in enumerate(CONFIGURATIONS):
            e = effects[(model, effect)]
            interval(ax, top + k, float(e["difference"]), float(e["low"]), float(e["high"]), color)
            ticks.append(top + k)
            labels.append(label)
    ax.set_yticks(ticks, labels, fontsize=LABEL, color=SECONDARY)
    ax.set_ylim(ticks[-1] + 0.7, -1.5)
    frame(fig, "Change in score with RAG, the corrector or both",
          "All 241 questions of the ten exams, three runs, every configuration with the timeout continuation.\n"
          "RAG: five passages of course material in each request. Corrector: the model checks its first answer\n"
          "and writes the final answer. Line: 95% interval from resampling the 86 exam problems.",
          "Initial responses of 27-28 November, corrector run on 8-9 December · graded by DeepSeek V4.1 Flash\n"
          "+ corrector reuses the saved initial responses of the continuation only, which controls for variability in "
          "the\nfirst request; the two RAG rows compare separately generated responses. Each interval compares one\n"
          "configuration with the continuation only.",
          top=1.75, bottom=1.9, left=0.27, right=0.97)
    save(fig, ROOT / "docs/results/figures/2x2/harness_comparison")


def main() -> None:
    style()
    plt.rcParams["pdf.fonttype"] = 42  # text in the PDF stays text
    continuation_chart()
    harness_chart()


if __name__ == "__main__":
    main()
