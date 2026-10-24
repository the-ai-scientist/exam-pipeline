#!/usr/bin/env python3
"""Charts and statistics of a report: the models compared overall and per category, with 95% intervals.

    uv run python analysis.py results/_reports/11-exams_no-solution-figures

Reads the report's items.csv (one row per grade) and writes into <report>/analysis/:

    overall.png      score per model on the parts without any figure, which every model answered
    points.png       where each model's points went: earned, lost on wrong answers, on empty answers, or never answered
    categories.png   one panel per kind of question (text only, with figures, multiple choice, calculation,
                     explanation): score per model with its interval, and over the answers with text
    by_exam.png      score per exam and model
    statistics.csv   the numbers behind the charts with their intervals, and the pairwise differences of the models

A score is the share of points over both runs. Its interval comes from a bootstrap over the parts: the parts are drawn
again with replacement many times and the score recomputed, so the interval shows how much the score depends on which
parts the exams happen to contain. Differences between two models are bootstrapped on the same draws (paired). Scores
are results and stay private; results/ is ignored by git.
"""

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # files only, no window
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

DRAWS = 2000  # bootstrap draws
SEED = 0  # so that the intervals are the same every time
COVERAGE = 0.9  # an exam cell is marked when a model has grades for fewer of the exam's parts than this

# The reference palette of the dataviz guide (light mode), and its chart chrome.
SURFACE, INK, SECONDARY, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # categorical slots 1-4, validated as adjacent stack colors
BLUE = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf",
        "#1c5cab", "#184f95", "#104281", "#0d366b"]  # sequential steps 100 to 700

NAMES = {"Kimi-K2.7-Code": "Kimi K2.7", "DeepSeek-V4.1-Flash": "DeepSeek V4.1 Flash", "GLM-5.3-Flash": "GLM-5.3 Flash",
         "Qwen3.6-35B-A3B": "Qwen 3.6 35B", "gemma-4-31B-it": "Gemma 4 31B", "Apertus-v1.5-70B": "Apertus v1.5 70B",
         "Apertus-v1.5-8B": "Apertus v1.5 8B", "gpt-oss-120b": "gpt-oss-120b"}


PARTIAL = ("Scores of models with many parts unanswered (the server ends every request after ten minutes) cover only "
           "the parts they finished.")


def model_name(row: dict) -> str:
    """A short display name, with "(images)" left out, since the runs of one model in a report used the same mode."""
    last = row["solver_model"].split("/")[-1]
    return NAMES.get(last, last)


def read_items(report: Path) -> tuple[list[dict], dict[tuple[str, str], dict]]:
    """The report's grades that are not stale, and every part with its points, answer type and figure count."""
    grades, parts = [], {}
    with (report / "items.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            part = (row["exam_id"], row["item_id"])
            parts[part] = {"max": float(row["max_points"]), "type": row["answer_type"], "figures": int(row["figures"]),
                           "exam": row["exam_id"]}
            if row["stale"]:
                continue
            grades.append({"model": model_name(row), "run": int(row["run"]), "part": part,
                           "points": float(row["points"]), "empty": row["answer_chars"] == "0"})
    return grades, parts


class Scores:
    """Points per model, part and run, for scores and bootstrap intervals over any subset of the parts."""

    def __init__(self, grades: list[dict], parts: dict[tuple[str, str], dict]) -> None:
        self.parts = parts
        self.points: dict[str, dict[tuple[str, str], list[tuple[float, bool]]]] = defaultdict(lambda: defaultdict(list))
        for g in grades:
            self.points[g["model"]][g["part"]].append((g["points"], g["empty"]))
        self.rng = np.random.default_rng(SEED)

    def models(self) -> list[str]:
        return list(self.points)

    def text_only(self, model: str) -> bool:
        """True for a model that was given only the parts without figures, such as one that reads no images."""
        return not any(self.parts[p]["figures"] for p in self.points[model])

    def asked(self, model: str, part: tuple[str, str]) -> bool:
        return not (self.text_only(model) and self.parts[part]["figures"])

    def label(self, model: str) -> str:
        return f"{model} (no figures)" if self.text_only(model) and self.has_figures() else model

    def has_figures(self) -> bool:
        return any(part["figures"] for part in self.parts.values())

    def with_images(self, order: list[str]) -> list[str]:
        """The models that were given the parts with figures; all of them when no part has figures."""
        return [m for m in order if not self.text_only(m)] if self.has_figures() else order

    def _arrays(self, model: str, subset: list, with_text: bool) -> tuple[np.ndarray, np.ndarray]:
        """Points and maximum per part of the subset, summed over the runs; a part without grades counts as 0 of 0."""
        got, top = [], []
        for part in subset:
            runs = [(p, e) for p, e in self.points[model].get(part, []) if not (with_text and e)]
            got.append(sum(p for p, _ in runs))
            top.append(self.parts[part]["max"] * len(runs))
        return np.array(got), np.array(top)

    def score(self, model: str, subset: list, with_text: bool = False) -> tuple[float, float, float, int]:
        """(score, low, high, graded parts) in per cent; nan when the model has no grade in the subset."""
        got, top = self._arrays(model, subset, with_text)
        if top.sum() == 0:
            return float("nan"), float("nan"), float("nan"), 0
        draws = self.rng.integers(0, len(subset), size=(DRAWS, len(subset)))
        totals = top[draws].sum(axis=1)
        shares = np.where(totals > 0, got[draws].sum(axis=1) / np.maximum(totals, 1e-9), np.nan)
        low, high = np.nanpercentile(100 * shares, [2.5, 97.5])
        return 100 * got.sum() / top.sum(), float(low), float(high), int((top > 0).sum())

    def difference(self, a: str, b: str, subset: list) -> tuple[float, float, float, float]:
        """Score of a minus score of b on the same bootstrap draws: (difference, low, high, share of draws above 0)."""
        got_a, top_a = self._arrays(a, subset, False)
        got_b, top_b = self._arrays(b, subset, False)
        draws = self.rng.integers(0, len(subset), size=(DRAWS, len(subset)))
        diff = 100 * (got_a[draws].sum(1) / top_a[draws].sum(1) - got_b[draws].sum(1) / top_b[draws].sum(1))
        low, high = np.percentile(diff, [2.5, 97.5])
        return 100 * (got_a.sum() / top_a.sum() - got_b.sum() / top_b.sum()), float(low), float(high), float(
            (diff > 0).mean())


def style() -> None:
    plt.rcParams.update({
        "font.family": ["Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"], "font.size": 10,
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": SECONDARY, "text.color": INK,
        "xtick.color": MUTED, "ytick.color": SECONDARY, "axes.grid": False,
        "axes.spines.top": False, "axes.spines.right": False, "axes.titlelocation": "left",
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlecolor": INK,
    })


def note(fig: plt.Figure, text: str) -> None:
    fig.text(0.01, 0.01, text, fontsize=8, color=MUTED, ha="left", va="bottom")


def heatmap_layout(fig: plt.Figure, image: matplotlib.image.AxesImage, top_inches: float) -> None:
    """Room below the heatmaps for the slanted model names and the footnote, room above for the titles, and a
    color bar on its own axes at the right, so that it never covers a cell."""
    height = fig.get_figheight()
    bottom, top = 1.9 / height, 1 - top_inches / height
    fig.subplots_adjust(bottom=bottom, top=top, left=0.08, right=0.9)
    cax = fig.add_axes((0.92, bottom, 0.012, top - bottom))
    fig.colorbar(image, cax=cax, label="score, %")


def ink_for(rgb: tuple) -> str:
    """White or ink for a label on a colored cell, by the cell's luminance."""
    r, g, b = rgb[:3]
    return "white" if 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.5 else INK


def overall(scores: Scores, order: list[str], subset: list, out: Path, rows: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(7.5, 0.42 * len(order) + 1.4))
    for y, model in enumerate(order):
        s, low, high, n = scores.score(model, subset)
        rows.append({"chart": "overall", "category": "no figures", "model": model, "score": s, "low": low,
                     "high": high, "parts": n})
        ax.plot([low, high], [y, y], color=SERIES[0], linewidth=2, solid_capstyle="round", zorder=2)
        ax.scatter([s], [y], s=60, color=SERIES[0], edgecolor=SURFACE, linewidth=2, zorder=3)
        ax.text(high + 1.5, y, f"{s:.1f}", va="center", fontsize=9, color=SECONDARY)
    ax.set_yticks(range(len(order)), order)
    ax.invert_yaxis()
    ax.set_xlim(0, 105)
    ax.set_xlabel("score, % of points (mean of 2 runs)")
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_title(f"Score on the {len(subset)} parts without figures, with 95% intervals")
    note(fig, "Every model answered all of these parts. Interval: bootstrap over the parts (2,000 draws).")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "overall.png", dpi=200)
    plt.close(fig)


def points(scores: Scores, order: list[str], subset: list, out: Path, rows: list[dict]) -> None:
    """Shares of the maximum points over both runs: earned, lost on answers with text, lost on empty answers, and
    parts without any answer (time limit or error)."""
    labels = ["earned", "lost: wrong or partial answer", "lost: empty answer (token limit)",
              "no answer (time limit or error)"]
    shown = scores.with_images(order)
    fig, ax = plt.subplots(figsize=(8.5, 0.42 * len(shown) + 1.9))
    for y, model in enumerate(shown):
        top = sum(scores.parts[p]["max"] for p in subset) * 2  # two runs
        earned = wrong = empty = 0.0
        graded = 0.0
        for part in subset:
            for p, e in scores.points[model].get(part, []):
                graded += scores.parts[part]["max"]
                earned += p
                if e:
                    empty += scores.parts[part]["max"] - p
                else:
                    wrong += scores.parts[part]["max"] - p
        missing = top - graded
        shares = [100 * v / top for v in (earned, wrong, empty, missing)]
        rows.append({"chart": "points", "category": "235 parts", "model": model,
                     **{f"share {label}": round(v, 1) for label, v in zip(labels, shares)}})
        left = 0.0
        for color, share in zip(SERIES, shares):
            ax.barh(y, share, left=left, height=0.6, color=color, edgecolor=SURFACE, linewidth=1)
            left += share
        if shares[0] >= 8:
            ax.text(shares[0] / 2, y, f"{shares[0]:.0f}%", va="center", ha="center", fontsize=8, color="white")
    ax.set_yticks(range(len(shown)), shown)
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("share of the maximum points, both runs")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.legend([plt.Rectangle((0, 0), 1, 1, color=c) for c in SERIES], labels, ncol=2, frameon=False, fontsize=8,
              loc="lower left", bbox_to_anchor=(0, 1.0))
    ax.set_title(f"Where the points of the {len(subset)} gradable parts went", pad=36)
    note(fig, "gpt-oss-120b is left out: it answered only the parts without figures.")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(out / "points.png", dpi=200)
    plt.close(fig)


def heatmap(ax: plt.Axes, values: np.ndarray, rows_labels: list[str], cols: list[str], marks: np.ndarray | None,
            cmap: LinearSegmentedColormap) -> matplotlib.image.AxesImage:
    image = ax.imshow(values, cmap=cmap, vmin=0, vmax=100, aspect="auto")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            v = values[i, j]
            if np.isnan(v):
                ax.text(j, i, "–", ha="center", va="center", fontsize=8, color=MUTED)
                continue
            star = "*" if marks is not None and marks[i, j] else ""
            ax.text(j, i, f"{v:.0f}{star}", ha="center", va="center", fontsize=8, color=ink_for(cmap(v / 100)))
    ax.set_xticks(range(len(cols)), cols, rotation=35, ha="right")
    ax.set_yticks(range(len(rows_labels)), rows_labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(cols)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(rows_labels)), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2)  # the surface gap between cells
    ax.tick_params(which="minor", length=0)
    return image


CATEGORIES = [  # (title, which parts): a part with several answer types counts in each of them
    ("All gradable parts", lambda part: True),
    ("Text only (no figure)", lambda part: part["figures"] == 0),
    ("With figures in the question", lambda part: part["figures"] > 0),
    ("Multiple choice", lambda part: "choice" in part["type"].split("+")),
    ("Calculation (derivation)", lambda part: "derivation" in part["type"].split("+")),
    ("Written explanation", lambda part: "explanation" in part["type"].split("+")),
]
MIN_PARTS = 10  # categories with fewer parts are not drawn: their score would mostly be noise


def categories(scores: Scores, order: list[str], subset: list, out: Path, rows: list[dict]) -> None:
    """One panel per kind of question, the same models in the same order in each: the score over all answers with its
    interval (filled dot), the score over the answers with text (ring), and how many parts a model was graded on
    when it is fewer than the panel has."""
    panels = [(title, [p for p in subset if keep(scores.parts[p])]) for title, keep in CATEGORIES]
    # A small report, such as the invented exam, has no category of ten parts; then every category with a part is drawn.
    panels = ([(title, parts) for title, parts in panels if len(parts) >= MIN_PARTS]
              or [(title, parts) for title, parts in panels if parts])
    columns = 3
    lines = -(-len(panels) // columns)
    fig, axes = plt.subplots(lines, columns, figsize=(13.5, lines * (0.36 * len(order) + 1.1) + 1.6),
                             sharex=True, sharey=True, squeeze=False)
    for ax, (title, parts) in zip(axes.flat, panels):
        has_figure = any(scores.parts[p]["figures"] for p in parts)
        for y, model in enumerate(order):
            s, low, high, n = scores.score(model, parts)
            if scores.text_only(model) and scores.has_figures() and has_figure:
                # its score would cover only the easier parts without figures, beside the others' full score
                ax.text(2, y, "only given the parts without figures", va="center", fontsize=8, color=MUTED)
                continue
            if n == 0:
                ax.text(2, y, "not given", va="center", fontsize=8, color=MUTED)
                continue
            text = scores.score(model, parts, with_text=True)[0]
            rows.append({"chart": "categories", "category": title, "model": model, "score": s, "low": low,
                         "high": high, "parts": n, "score of answers with text": text})
            ax.plot([low, high], [y, y], color=SERIES[0], linewidth=2, solid_capstyle="round", zorder=2)
            if abs(text - s) >= 1:
                ax.scatter([text], [y], s=46, facecolor=SURFACE, edgecolor=SERIES[0], linewidth=1.6, zorder=3)
            ax.scatter([s], [y], s=46, color=SERIES[0], edgecolor=SURFACE, linewidth=1.6, zorder=4)
            if n < len(parts):
                ax.text(104, y, f"{n}/{len(parts)}", va="center", fontsize=7.5, color=MUTED, clip_on=False)
        ax.set_title(f"{title} ({len(parts)} parts)", fontsize=10.5)
        ax.set_yticks(range(len(order)), order)
        ax.set_xlim(0, 102)
        ax.set_xticks(range(0, 101, 20))
        ax.set_ylim(len(order) - 0.5, -0.5)
        ax.xaxis.grid(True, color=GRID, linewidth=1)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    for ax in axes.flat[len(panels):]:
        ax.set_visible(False)
    for ax in axes[-1]:
        ax.set_xlabel("score, % of points")
    handles = [plt.Line2D([], [], marker="o", linestyle="-", markersize=7, color=SERIES[0], linewidth=2),
               plt.Line2D([], [], marker="o", linestyle="", markersize=7, markerfacecolor=SURFACE,
                          markeredgecolor=SERIES[0], markeredgewidth=1.6)]
    fig.legend(handles, ["all answers, with 95% interval", "answers with text (empty answers left out)"], ncol=2,
               frameon=False, loc="upper left", bbox_to_anchor=(0.01, 1 - 0.55 / fig.get_figheight()), fontsize=9)
    fig.suptitle("How the models do on each kind of question, mean of 2 runs", x=0.01, ha="left", fontweight="bold")
    note(fig, "A part with several answer types counts in each (a calculation with an explanation is in both). Drawings "
              "are not shown: too few are gradable yet.\nx/y: the model was graded on x of the y parts, the others "
              "stopped by the server's ten-minute limit. The ring is drawn where it differs from the dot.")
    fig.tight_layout(rect=(0, 0.06, 1, 1 - 0.85 / fig.get_figheight()))
    fig.savefig(out / "categories.png", dpi=200)
    plt.close(fig)


def by_exam(scores: Scores, order: list[str], subset: list, out: Path, rows: list[dict], cmap) -> None:
    exams = sorted({scores.parts[p]["exam"] for p in subset})
    values = np.full((len(exams), len(order)), np.nan)
    marks = np.zeros_like(values, dtype=bool)
    for i, exam in enumerate(exams):
        parts = [p for p in subset if scores.parts[p]["exam"] == exam]
        for j, model in enumerate(order):
            s, low, high, n = scores.score(model, parts)
            values[i, j] = s
            asked = [p for p in parts if scores.asked(model, p)]
            marks[i, j] = 0 < n < COVERAGE * len(asked)
            rows.append({"chart": "by_exam", "category": exam, "model": model, "score": s, "low": low, "high": high,
                         "parts": n})
    sort = np.argsort(-np.nanmean(values, axis=1))
    values, marks = values[sort], marks[sort]
    labels = [f"{exams[k]} ({sum(1 for p in subset if scores.parts[p]['exam'] == exams[k])})" for k in sort]
    fig, ax = plt.subplots(figsize=(10, 0.45 * len(exams) + 1.9 + 0.5 + 0.6))
    image = heatmap(ax, values, labels, [scores.label(m) for m in order], marks, cmap)
    heatmap_layout(fig, image, top_inches=0.5)
    ax.set_title("Score per exam (gradable parts in brackets), mean of 2 runs")
    note(fig, "* graded on fewer than 90% of the parts the model was given, mostly because the server ends every "
              "request after ten minutes;\nthe score covers only the parts the model finished. – no part of the exam "
              "was given to the model.")
    fig.savefig(out / "by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Charts and statistics of a report of pipeline.py.")
    parser.add_argument("report", type=Path, help="a report folder, such as results/_reports/11-exams_no-figures")
    args = parser.parse_args(argv)
    grades, parts = read_items(args.report)
    scores = Scores(grades, parts)
    subset = sorted(parts)
    without = [p for p in subset if parts[p]["figures"] == 0]
    complete = [m for m in scores.models() if all(p in scores.points[m] for p in without)]
    order = sorted(scores.models(), key=lambda m: -scores.score(m, without)[0] if m in complete else 0)
    out = args.report / "analysis"
    out.mkdir(exist_ok=True)
    style()
    cmap = LinearSegmentedColormap.from_list("blue", BLUE)
    rows: list[dict] = []
    overall(scores, [m for m in order if m in complete], without, out, rows)
    points(scores, order, subset, out, rows)
    categories(scores, order, subset, out, rows)
    by_exam(scores, order, subset, out, rows, cmap)
    ranked = [m for m in order if m in complete]
    for a, b in zip(ranked, ranked[1:]):
        d, low, high, above = scores.difference(a, b, without)
        rows.append({"chart": "difference", "category": f"no figures: {a} minus {b}", "model": a, "score": d,
                     "low": low, "high": high, "parts": len(without), "share of draws above 0": round(above, 3)})
    first = ["chart", "category", "model", "score", "low", "high", "parts"]
    fields = first + sorted({key for row in rows for key in row} - set(first))
    with (out / "statistics.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: (round(v, 1) if isinstance(v, float) else v) for k, v in row.items()})
    print(f"{len(grades)} grades of {len(parts)} parts and {len(scores.models())} models -> {out}: overall.png, "
          "points.png, categories.png, by_exam.png, statistics.csv")


if __name__ == "__main__":
    main()
