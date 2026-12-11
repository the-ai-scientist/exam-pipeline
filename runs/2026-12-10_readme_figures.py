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


COLUMN = 1.14  # the right edge of the value column, as a share of the plot's width


def readme_chrome(fig: plt.Figure, ax: plt.Axes, key_color: str, key_at: float) -> None:
    """What both README charts share: a darker zero line labelled No change, the header of the value column, and a
    key to the dots and lines, key_at inches below the top of the figure."""
    ax.axvline(0, color=SECONDARY, linewidth=1.2, zorder=1.5)  # darker than the grid: no change
    above = blended_transform_factory(ax.transData, ax.transAxes)  # x in points of score, y above the plot
    ax.text(0, 1.01, "No change", transform=above, ha="center", va="bottom", fontsize=LABEL, color=SECONDARY)
    ax.text(COLUMN, 1.01, "Change (pp)", transform=ax.transAxes, ha="right", va="bottom", fontsize=LABEL,
            color=SECONDARY)
    ax.tick_params(axis="x", labelsize=LABEL + 1)
    ax.xaxis.label.set_fontsize(LABEL + 2)
    fig.legend(handles=[Line2D([], [], linestyle="none", marker="o", markersize=9, color=key_color,
                               markeredgecolor=SURFACE),
                        Line2D([], [], color=key_color, linewidth=3, solid_capstyle="round")],
               labels=["change in score", "95% confidence interval"], loc="upper left",
               bbox_to_anchor=(0.01, 1 - key_at / fig.get_figheight()), ncol=2, frameon=False, fontsize=LABEL,
               borderpad=0, borderaxespad=0, handlelength=1.8, handletextpad=0.6, columnspacing=1.8)


def value(ax: plt.Axes, y: float, change: float) -> None:
    """The change in the value column right of the plot."""
    ax.text(COLUMN, y, f"{change:+.1f}", transform=ax.get_yaxis_transform(), ha="right", va="center",
            fontsize=NUMBER + 3, color=INK)


def continuation_chart() -> None:
    """Only the changes: the scores before and after come from another night and prompt than those of the harness
    chart, so they would contradict its continuation-only scores."""
    rows = sorted((r for r in read(CONTINUATION) if r["parts"] == "all parts"), key=lambda r: -float(r["difference"]))
    fig, ax = plt.subplots(figsize=(10.5, 6.4))
    axis(ax, (-4, 44), range(0, 50, 10), "Change in exam score (percentage points)")
    for y, r in enumerate(rows):
        change = float(r["difference"])
        interval(ax, y, change, float(r["difference_low"]), float(r["difference_high"]), BLUE, value=False, size=80)
        value(ax, y, change)
    ax.set_yticks(range(len(rows)), [name(r["model"]) for r in rows], fontsize=LABEL + 3, color=INK)
    ax.set_ylim(len(rows) - 0.4, -0.6)
    frame(fig, "A second chance after a timeout produced clear score gains for four of six models",
          "We scored the same initial responses in both conditions across 241 questions from 10 exams.\n"
          "When a response timed out, the model got one more request to finish it.",
          "Graded by DeepSeek V4.1 Flash",
          top=1.95, bottom=1.2, left=0.23, right=0.85, footer_size=LABEL)
    readme_chrome(fig, ax, BLUE, 1.33)
    save(fig, ROOT / "docs/results/figures/harness-1/continuation_change")


def harness_chart() -> None:
    """Each model's change with RAG, the corrector or both against the continuation only, with the continuation-only
    score next to the model's name; the replay design and the dates are in docs/results/combined.md."""
    effects = {(r["model"], r["effect"]): r for r in read(TWO_BY_TWO / "effects.csv") if r["parts"] == "all exams"}
    scores = {r["model"]: r for r in read(TWO_BY_TWO / "scores.csv") if r["parts"] == "all exams"}
    models = [m for m in scores if name(m) in MODELS]
    fig, ax = plt.subplots(figsize=(10.5, 10.4))
    axis(ax, (-4, 12), range(-4, 13, 2), "Change in exam score (percentage points)")
    ticks, labels = [], []
    for m, model in enumerate(models):
        top = m * (len(CONFIGURATIONS) + 1.6)
        header = ax.text(-0.4, top - 1.0, name(model), transform=ax.get_yaxis_transform(), ha="left", va="center",
                         fontsize=LABEL + 3, color=INK, fontweight="bold")
        ax.annotate(f"{float(scores[model]['continue']):.1f}% with the continuation alone", xy=(1, 0.5),
                    xycoords=header, xytext=(10, 0), textcoords="offset points", ha="left", va="center",
                    fontsize=NUMBER + 1, color=SECONDARY, bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1})
        for k, (effect, label, color) in enumerate(CONFIGURATIONS):
            e = effects[(model, effect)]
            interval(ax, top + k, float(e["difference"]), float(e["low"]), float(e["high"]), color, value=False,
                     size=80)
            value(ax, top + k, float(e["difference"]))
            ticks.append(top + k)
            labels.append(label)
    ax.set_yticks(ticks, labels, fontsize=LABEL + 1, color=SECONDARY)
    ax.set_ylim(ticks[-1] + 0.7, -1.6)
    frame(fig, "Adding retrieval and a corrector together improved scores for all four models",
          "Every setup used the timeout continuation. The chart shows the score change from adding retrieval,\n"
          "a corrector, or both. Retrieval (RAG) adds relevant course excerpts to each request, and the\n"
          "corrector checks and revises the model's first answer.",
          "Graded by DeepSeek V4.1 Flash",
          top=2.35, bottom=1.2, left=0.27, right=0.85, footer_size=LABEL)
    readme_chrome(fig, ax, SECONDARY, 1.68)
    save(fig, ROOT / "docs/results/figures/2x2/harness_comparison")


def main() -> None:
    style()
    plt.rcParams["pdf.fonttype"] = 42  # text in the PDF stays text
    continuation_chart()
    harness_chart()


if __name__ == "__main__":
    main()
