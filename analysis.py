#!/usr/bin/env python3
"""Charts and statistics of a report: the models compared overall and per category, with 95% intervals.

    uv run python analysis.py results/_reports/11-exams_no-solution-figures

Reads the report's items.csv (one row per grade) and writes into <report>/analysis/:

    overall.png      score per model on the parts without any figure, which every model answered
    points.png       where each model's points went: earned, lost on wrong answers, on empty answers, or never answered
    by_type.png      score per answer type and model, over all answers and over the answers with text
    by_exam.png      score per exam and model
    figures.png      score without and with question figures, over all answers and over the answers with text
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
MIN_TYPE_PARTS = 10  # answer types with fewer parts are left out of by_type.png
COVERAGE = 0.9  # an exam cell is marked when a model has grades for fewer of the exam's parts than this

# The reference palette of the dataviz guide (light mode), and its chart chrome.
SURFACE, INK, SECONDARY, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]  # categorical slots 1-4, validated as adjacent stack colors
BLUE = ["#cde2fb", "#b7d3f6", "#9ec5f4", "#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf",
        "#1c5cab", "#184f95", "#104281", "#0d366b"]  # sequential steps 100 to 700
LIGHT_DOT, DARK_DOT = "#86b6ef", "#1c5cab"  # steps 250 and 550, for the two ends of a dumbbell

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


def by_type(scores: Scores, order: list[str], subset: list, out: Path, rows: list[dict], cmap) -> None:
    counts = defaultdict(int)
    for p in subset:
        counts[scores.parts[p]["type"]] += 1
    types = [t for t, n in sorted(counts.items(), key=lambda x: -x[1]) if n >= MIN_TYPE_PARTS] or sorted(counts)
    fig, axes = plt.subplots(1, 2, figsize=(12, 0.55 * len(types) + 1.9 + 0.9 + 0.6), sharey=True)
    for ax, with_text, title in ((axes[0], False, "all answers"), (axes[1], True, "answers with text")):
        values = np.full((len(types), len(order)), np.nan)
        for i, t in enumerate(types):
            parts = [p for p in subset if scores.parts[p]["type"] == t]
            for j, model in enumerate(order):
                s, low, high, n = scores.score(model, parts, with_text)
                values[i, j] = s
                rows.append({"chart": "by_type", "category": f"{t} ({title})", "model": model, "score": s,
                             "low": low, "high": high, "parts": n})
        image = heatmap(ax, values, [f"{t} ({counts[t]})" for t in types], order, None, cmap)
        ax.set_title(title)
    heatmap_layout(fig, image, top_inches=0.9)
    fig.suptitle("Score per answer type (parts in brackets), mean of 2 runs", x=0.01, ha="left", fontweight="bold")
    note(fig, "Answers with text leave out the answers cut off at the token limit before the model wrote anything; "
              "those are graded 0. Types with fewer than 10 parts are left out.\n" + PARTIAL)
    fig.savefig(out / "by_type.png", dpi=200, bbox_inches="tight")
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


def figures(scores: Scores, order: list[str], subset: list, out: Path, rows: list[dict]) -> None:
    without = [p for p in subset if scores.parts[p]["figures"] == 0]
    with_fig = [p for p in subset if scores.parts[p]["figures"] > 0]
    shown = scores.with_images(order)
    fig, axes = plt.subplots(1, 2, figsize=(11, 0.42 * len(shown) + 1.9), sharey=True)
    for ax, with_text, title in ((axes[0], False, "all answers"), (axes[1], True, "answers with text")):
        for y, model in enumerate(shown):
            a = scores.score(model, without, with_text)
            b = scores.score(model, with_fig, with_text)
            for category, s in ((f"without figures ({title})", a), (f"with question figures ({title})", b)):
                rows.append({"chart": "figures", "category": category, "model": model, "score": s[0], "low": s[1],
                             "high": s[2], "parts": s[3]})
            ax.plot([a[0], b[0]], [y, y], color=GRID, linewidth=2, zorder=1)
            ax.scatter([a[0]], [y], s=60, color=LIGHT_DOT, edgecolor=SURFACE, linewidth=2, zorder=3)
            ax.scatter([b[0]], [y], s=60, color=DARK_DOT, edgecolor=SURFACE, linewidth=2, zorder=3)
        ax.set_yticks(range(len(shown)), shown)
        ax.invert_yaxis() if ax is axes[0] else None
        ax.set_xlim(0, 100)
        ax.set_xlabel("score, %")
        ax.xaxis.grid(True, color=GRID, linewidth=1)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
        ax.set_title(title)
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=8, color=c) for c in (LIGHT_DOT, DARK_DOT)]
    fig.legend(handles, [f"without figures ({len(without)} parts)", f"with question figures ({len(with_fig)} parts)"],
               ncol=2, frameon=False, loc="upper left", bbox_to_anchor=(0.01, 0.93), fontsize=9)
    fig.suptitle("Score without and with question figures, mean of 2 runs", x=0.01, ha="left", fontweight="bold")
    note(fig, "Answers with text leave out the answers cut off at the token limit before the model wrote anything.\n"
              + PARTIAL)
    fig.tight_layout(rect=(0, 0.08, 1, 0.88))
    fig.savefig(out / "figures.png", dpi=200)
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
    by_type(scores, order, subset, out, rows, cmap)
    by_exam(scores, order, subset, out, rows, cmap)
    figures(scores, order, subset, out, rows)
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
          "points.png, by_type.png, by_exam.png, figures.png, statistics.csv")


if __name__ == "__main__":
    main()
