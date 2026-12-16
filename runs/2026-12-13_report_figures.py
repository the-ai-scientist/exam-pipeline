"""The two charts of the course report, drawn at their printed size for the ACM two-column template.

    uv run python runs/2026-12-13_report_figures.py <report folder>

Reads the tables that the experiments' own scripts write, and sends no request:
- results/v2/_reports/11-exams/analysis/<grader>/statistics.csv, from analysis.py: the share of the maximum points
  each model of baseline v2 earned, lost on wrong or partial answers and lost on empty answers (the "points" rows);
- results/harness-1/rerun-compare-without-physik-bauing/scores.csv, from runs/2026-11-15_harness1_rerun_compare.py:
  each model's change with the continuation on the 241 questions, on the same initial responses;
- results/2x2/effects.csv, from runs/2026-12-10_2x2.py: the change with RAG, the corrector or both against the
  continuation only, runs 1 to 3.
Writes <report folder>/figures/baseline_points.pdf (one column) and harness_changes.pdf (full width). The charts have
no title, subtitle or footer: the report's captions carry them. The numbers are the same as in the README's charts
and docs/results/figures/baseline-v2/points.png. No exam text.
"""

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from analysis import BLUE, EMPTY, GRID, INK, MUTED, ORANGE, SECONDARY

POINTS = ROOT / "results/v2/_reports/11-exams/analysis/RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-images/statistics.csv"
CONTINUATION = ROOT / "results/harness-1/rerun-compare-without-physik-bauing/scores.csv"
EFFECTS = ROOT / "results/2x2/effects.csv"
MODELS = ("DeepSeek V4.1 Flash", "Qwen 3.6 35B", "Gemma 4 31B", "Apertus v1.5 70B")  # the harness experiments
CONFIGURATIONS = (("excerpts without corrector", "+ RAG", "#00b894"),  # the colours of the README chart
                  ("corrector without excerpts", "+ corrector", ORANGE),
                  ("both", "+ RAG + corrector", "#6a4ce2"))
TEXT, NUMBER = 8, 7.5  # font sizes in points at the printed size; the report's captions are 8 pt
COLUMN, FULL = 3.33, 7.0  # widths in inches of one column and of the full text width in the template


def style() -> None:
    plt.rcParams.update({
        "font.family": ["Helvetica Neue", "Helvetica", "Arial"], "font.size": TEXT, "pdf.fonttype": 42,
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "axes.edgecolor": GRID, "axes.labelcolor": SECONDARY, "axes.labelsize": TEXT, "text.color": INK,
        "xtick.color": SECONDARY, "ytick.color": INK, "xtick.labelsize": NUMBER, "ytick.labelsize": TEXT,
        "axes.spines.top": False, "axes.spines.right": False, "axes.unicode_minus": True,
    })


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def signed(x: float) -> str:
    return f"{x:+.1f}".replace("-", "−")


def points_chart(out: Path) -> None:
    """Where each model's points went in baseline v2, as in analysis.points: the shares are of the maximum points
    without the answers the grader failed to grade (DeepSeek's 1%), which are left out of the score too."""
    rows = []
    for r in read(POINTS):
        if r["chart"] != "points" or r["model"] == "gpt-oss-120b":  # given only the questions without figures
            continue
        graded = 100 - float(r["share not graded by the grader (left out of the score)"])
        shares = [100 * float(r[k]) / graded for k in ("share earned", "share lost on a wrong or partial answer",
                                                       "share cut off before anything was written (token or time limit)")]
        rows.append((r["model"], shares))
    rows.sort(key=lambda row: -row[1][0])
    colors, inks = (BLUE, ORANGE, EMPTY), ("white", INK, INK)
    fig, ax = plt.subplots(figsize=(COLUMN, 2.25))
    for y, (model, shares) in enumerate(rows):
        left = 0.0
        for share, color, ink in zip(shares, colors, inks):
            ax.barh(y, share, left=left, height=0.68, color=color, edgecolor="white", linewidth=0.8)
            if share >= 8:
                ax.text(left + share / 2, y, f"{share:.0f}%", ha="center", va="center", fontsize=NUMBER, color=ink)
            left += share
    ax.set_yticks(range(len(rows)), [m for m, _ in rows])
    ax.set_ylim(len(rows) - 0.5, -0.5)
    ax.set_xlim(0, 100)
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel("Share of the maximum points (%)")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)
    handles = [Rectangle((0, 0), 1, 1, color=c) for c in colors]
    fig.legend(handles, ["Earned", "Lost: wrong or partial", "Lost: empty"], ncol=3, frameon=False,
               fontsize=NUMBER, loc="lower left", bbox_to_anchor=(0.0, 0.985), handlelength=1.0, handletextpad=0.4,
               columnspacing=0.9, borderaxespad=0)
    fig.savefig(out / "baseline_points.pdf", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print(f"-> {out / 'baseline_points.pdf'}")


def interval(ax: plt.Axes, y: float, change: float, low: float, high: float, color: str) -> None:
    ax.plot([low, high], [y, y], color=color, linewidth=1.8, solid_capstyle="round", zorder=2)
    ax.scatter([change], [y], s=16, color=color, edgecolor="white", linewidth=0.6, zorder=3)
    ax.annotate(signed(change), xy=(high, y), xytext=(4, 0), textcoords="offset points", va="center",
                fontsize=NUMBER, color=INK)


def axis(ax: plt.Axes, xlim: tuple, ticks: list) -> None:
    ax.set_xlim(*xlim)
    ax.set_xticks(ticks, [f"{t:+d}".replace("-", "\u2212") if t else "0" for t in ticks])
    ax.axvline(0, color=MUTED, linewidth=0.9, zorder=1)
    ax.grid(axis="x", color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    ax.set_xlabel("Change in score (pp)")
    ax.tick_params(axis="y", length=0)
    ax.spines["left"].set_visible(False)


def harness_chart(out: Path) -> None:
    """(a) the change with the continuation, six models; (b) the change with RAG, the corrector or both, four models."""
    fig = plt.figure(figsize=(FULL, 2.75))
    height = 2.1 / 2.75
    a = fig.add_axes((1.02 / FULL, 0.47 / 2.75, 2.2 / FULL, height))
    b = fig.add_axes((4.62 / FULL, 0.47 / 2.75, 2.2 / FULL, height))

    rows = sorted((r for r in read(CONTINUATION) if r["parts"] == "all parts"), key=lambda r: -float(r["difference"]))
    for y, r in enumerate(rows):
        interval(a, y, float(r["difference"]), float(r["difference_low"]), float(r["difference_high"]), BLUE)
    a.set_yticks(range(len(rows)), [r["model"] for r in rows])
    a.set_ylim(len(rows) - 0.5, -0.5)
    axis(a, (-3, 50), [0, 10, 20, 30, 40])

    effects = {(r["model"].removesuffix(" 1017"), r["effect"]): r for r in read(EFFECTS) if r["parts"] == "all exams"}
    ticks, labels, y = [], [], 0.0
    for model in MODELS:
        b.text(-0.02, y, model, transform=b.get_yaxis_transform(), ha="right", va="center", fontsize=TEXT,
               fontweight="bold", color=INK)
        y += 1
        for effect, label, color in CONFIGURATIONS:
            r = effects[(model, effect)]
            interval(b, y, float(r["difference"]), float(r["low"]), float(r["high"]), color)
            ticks.append(y)
            labels.append(label)
            y += 1
        y += 0.6
    b.set_yticks(ticks, labels)
    b.set_ylim(y - 1.1, -0.6)
    axis(b, (-4.5, 13.5), [-4, 0, 4, 8, 12])

    for ax, title in ((a, "(a) The same responses,\nwithout and with one continuation"),
                      (b, "(b) RAG, corrector or both,\nagainst the continuation only")):
        ax.text(-0.47 if ax is a else -0.55, 1.03, title, transform=ax.transAxes, ha="left", va="bottom",
                fontsize=TEXT, fontweight="bold", color=INK)
    fig.savefig(out / "harness_changes.pdf", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print(f"-> {out / 'harness_changes.pdf'}")


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    out = Path(sys.argv[1]) / "figures"
    out.mkdir(parents=True, exist_ok=True)
    style()
    points_chart(out)
    harness_chart(out)


if __name__ == "__main__":
    main()
