"""The 2x2 of the final runs: continue, +RAG, +correct and +RAG+correct, on the same answers of runs 1-3.

    uv run python runs/2026-12-10_2x2.py

Reads four arms: the RAG run's bare+continue and bare+continue+rag-courses (results/rag-full, runs/2026-11-27_rag_full.sh)
and the corrector replayed on each of them (results/correct-replayed and results/rag-correct, runs/2026-12-08_*.sh).
A corrected answer gets its points by the rules of runs/2026-12-09_correct_compare.py: where the proposal was handed
in, or the corrector gave no answer, it keeps the proposal's grade. The four arms are compared on the same answers:
runs 1-3 (the corrected arm without excerpts has three runs), every part, a missing answer scoring 0, and a part of a
run left out of all four arms when one of them holds an answer the grader failed to grade.

Prints, and writes to results/2x2/,
- scores.csv: each arm's score per model, on all parts, on each kind of part and by figure in the question;
- effects.csv: the corrector's effect without and with the excerpts, the excerpts' effect without and with the
  corrector, both together, and the interaction (the corrector's effect with the excerpts minus without), each with
  its 95% paired bootstrap interval over the problems; the effects of one model and group share the same draws;
and draws into docs/results/figures/2x2/, as PNG and PDF,
- 2x2_scores: each model's four scores, with the effects and their intervals on the arrows between them;
- 2x2_corrector_by_group: the corrector's effect by kind of part and figure, without and with the excerpts.
- harness_comparison, for the README: each model's change with the excerpts, the corrector or both, against the
  continuation only.
The intervals cover the sampling of problems, not the variation from run to run. No exam text.
"""

import csv
import importlib.util
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

import analysis
from analysis import BLUE, GRID, INK, LABEL, MUTED, NUMBER, ORANGE, SECONDARY, SMALL, SURFACE, Report, frame, short, style


def load(name: str, file: str):
    """A script of runs/, whose name starts with a date, as a module."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "runs" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare = load("correct_compare", "2026-12-09_correct_compare.py")
rag_figures = load("rag_full_figures", "2026-11-28_rag_full_figures.py")

OUT = ROOT / "docs/results/figures/2x2"
TABLES = ROOT / "results/2x2"
RUNS = (1, 2, 3)
ARMS = ("continue", "rag", "correct", "rag_correct")
# the arms' folders: (results folder, arm), and for a corrected arm the arm its proposals come from
FOLDERS = {"continue": ("results/rag-full", "bare+continue"), "rag": ("results/rag-full", "bare+continue+rag-courses"),
           "correct": ("results/correct-replayed", "correct+continue"),
           "rag_correct": ("results/rag-correct", "correct+continue+rag-courses")}
PROPOSALS = {"correct": "continue", "rag_correct": "rag"}
EFFECTS = {"corrector without excerpts": ("correct", "continue"), "corrector with excerpts": ("rag_correct", "rag"),
           "excerpts without corrector": ("rag", "continue"), "excerpts with corrector": ("rag_correct", "correct"),
           "both": ("rag_correct", "continue")}
MODELS = rag_figures.MODELS
GROUPS = rag_figures.GROUPS[:rag_figures.SCORE_GROUPS]  # all parts, the four kinds, figure in the question or not
CELL = "#f0efec"  # the neutral midpoint of the diverging colours
RED = rag_figures.DIVERGING[0]


def groups_of_parts(results: Path) -> dict:
    """{group: set of parts} for the groups of the RAG run's charts, from the report's items."""
    groups = defaultdict(set)
    with (compare.report_folder(results, "bare+continue") / "items.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            part = (row["exam_id"], row["item_id"])
            figure = "figures in the question" if int(row["question_figures"]) else "no figures in the question"
            for group in ("all exams", rag_figures.kind(set(row["answer_type"].split("+"))), figure):
                groups[group].add(part)
    return groups


def answer_points() -> tuple[dict, Counter, Report]:
    """{(model, run, exam, part): {arm: points}} on the answers all four arms can be compared on, how many were left
    out and why, and the RAG run's report for the parts' problems and maxima."""
    arms = {arm: compare.read_arm(ROOT / folder, name) for arm, (folder, name) in FOLDERS.items()}
    report = Report(compare.report_folder(ROOT / "results/rag-full", "bare+continue"))
    models = sorted({key[0] for key in arms["correct"][1]})
    points, left = {}, Counter()
    for model in models:
        for run in RUNS:
            for part in sorted(report.parts):
                key = (model, run) + part
                row = {}
                for arm in ARMS:
                    got, answered, text = arms[arm]
                    if arm in PROPOSALS:
                        proposal = row[PROPOSALS[arm]]
                        handed_in = key in text and text[key] == arms[PROPOSALS[arm]][2].get(key)
                        row[arm] = proposal if handed_in or key not in answered else got.get(key)
                        if handed_in:
                            left[f"{arm}: proposal handed in, its grade kept"] += 1
                        elif key not in answered and key in arms[PROPOSALS[arm]][1]:
                            left[f"{arm}: no correction, the proposal's grade"] += 1
                    else:
                        row[arm] = got.get(key) if key in answered else 0.0
                if any(value is None for value in row.values()):
                    left["left out of all arms: an answer without a grade"] += 1
                    continue
                points[key] = row
    return points, left, report


def compare_arms(points: dict, report: Report, model: str, subset: set) -> tuple[np.ndarray, dict]:
    """The four arms' scores on the subset, and every effect with its 95% interval from resampling the problems."""
    sums = defaultdict(lambda: np.zeros(len(ARMS) + 1))  # (exam, problem): the arms' points, then the maximum
    for key, row in points.items():
        part = key[2:]
        if short(key[0]) == model and part in subset:
            info = report.parts[part]
            sums[(info["exam"], info["problem"])] += [row[arm] for arm in ARMS] + [info["max"]]
    table = np.array(list(sums.values()))
    total = table.sum(axis=0)
    score = 100 * total[:-1] / total[-1]
    rng = np.random.default_rng(analysis.SEED)
    drawn = table[rng.integers(0, len(table), size=(analysis.DRAWS, len(table)))].sum(axis=1)
    drawn = 100 * drawn[:, :-1] / drawn[:, -1:]

    def effect(values: np.ndarray, value: float) -> dict:
        """Rounded as printed, so that a cell is framed or an arrow coloured only if its printed interval excludes
        zero."""
        low, high = np.percentile(values, [2.5, 97.5])
        return {"difference": round(float(value), 1), "low": round(float(low), 1), "high": round(float(high), 1)}

    at = {arm: i for i, arm in enumerate(ARMS)}
    effects = {name: effect(drawn[:, at[a]] - drawn[:, at[b]], score[at[a]] - score[at[b]])
               for name, (a, b) in EFFECTS.items()}
    effects["interaction"] = effect(
        (drawn[:, at["rag_correct"]] - drawn[:, at["rag"]]) - (drawn[:, at["correct"]] - drawn[:, at["continue"]]),
        (score[at["rag_correct"]] - score[at["rag"]]) - (score[at["correct"]] - score[at["continue"]]))
    return score, effects


def clear(effect: dict) -> bool:
    return effect["low"] > 0 or effect["high"] < 0


def arrow(ax: plt.Axes, start: tuple, end: tuple, effect: dict, horizontal: bool) -> None:
    """An arrow from one arm to the other, with the change and its interval beside it: blue (higher) or red (lower)
    and bold where the interval excludes zero, grey otherwise, as in the charts of changes."""
    color = BLUE if effect["low"] > 0 else RED if effect["high"] < 0 else MUTED
    ax.annotate("", xy=end, xytext=start, arrowprops={"arrowstyle": "-|>", "color": color, "linewidth": 2,
                                                      "mutation_scale": 16, "shrinkA": 0, "shrinkB": 0})
    value = rag_figures.signed(effect["difference"])
    interval = f"{rag_figures.signed(effect['low'])} to {rag_figures.signed(effect['high'])}"
    weight = "bold" if clear(effect) else "normal"
    if horizontal:
        x = (start[0] + end[0]) / 2
        ax.text(x, start[1] - 0.1, value, ha="center", va="bottom", fontsize=LABEL + 2, color=INK, fontweight=weight)
        ax.text(x, start[1] + 0.1, interval, ha="center", va="top", fontsize=LABEL, color=SECONDARY)
    else:
        y = (start[1] + end[1]) / 2
        ax.text(start[0] + 0.08, y - 0.02, value, ha="left", va="bottom", fontsize=LABEL + 2, color=INK,
                fontweight=weight)
        ax.text(start[0] + 0.08, y + 0.02, interval, ha="left", va="top", fontsize=LABEL, color=SECONDARY)


def square(ax: plt.Axes, model: str, score: np.ndarray, effects: dict, headers: bool) -> None:
    """The 2x2 of one model: its name, a cell per arm with its score, an arrow for each effect."""
    width, height = 0.9, 0.56
    centers = {"continue": (0.45, 0.3), "correct": (2.15, 0.3), "rag": (0.45, 1.5), "rag_correct": (2.15, 1.5)}
    for arm, (x, y) in centers.items():
        ax.add_patch(Rectangle((x - width / 2, y - height / 2), width, height, facecolor=CELL, edgecolor="none"))
        ax.text(x, y, f"{score[ARMS.index(arm)]:.1f}%", ha="center", va="center", fontsize=20, color=INK,
                fontweight="bold")
    gap = 0.06
    for left, right in (("continue", "correct"), ("rag", "rag_correct")):
        (x0, y), (x1, _) = centers[left], centers[right]
        name = "corrector without excerpts" if left == "continue" else "corrector with excerpts"
        arrow(ax, (x0 + width / 2 + gap, y), (x1 - width / 2 - gap, y), effects[name], horizontal=True)
    for top, bottom in (("continue", "rag"), ("correct", "rag_correct")):
        (x, y0), (_, y1) = centers[top], centers[bottom]
        name = "excerpts without corrector" if top == "continue" else "excerpts with corrector"
        arrow(ax, (x, y0 + height / 2 + gap), (x, y1 - height / 2 - gap), effects[name], horizontal=False)
    for x, text in ((0.45, "no corrector"), (2.15, "with a corrector")):
        ax.text(x, -0.12, text, ha="center", va="bottom", fontsize=LABEL, color=SECONDARY)
    if headers:  # the rows' names, on the left panels only
        for y, text in ((0.3, "no\nexcerpts"), (1.5, "five\nexcerpts")):
            ax.text(-0.1, y, text, ha="right", va="center", fontsize=LABEL, color=SECONDARY, linespacing=1.3)
    ax.text(0.0, -0.5, model, ha="left", va="bottom", fontsize=LABEL + 2, color=INK, fontweight="bold")
    ax.set_xlim(-0.95 if headers else -0.35, 3.0)
    ax.set_ylim(1.95, -0.8)
    ax.axis("off")


def footer(problems: int) -> str:
    return (f"Runs 1-3 · intervals from resampling the {problems} exam problems · changes computed from unrounded "
            "scores · graded by DeepSeek V4.1 Flash 1017 · the exam problems are unreviewed drafts\n"
            "The corrector checked the saved first answers, so its changes compare the same first answers, while the "
            "excerpts' changes compare answers written separately:\nthe corrector's intervals are narrower by design. "
            "Over all 5 runs of the RAG run, the excerpts' changes without the corrector differ slightly.")


def save(fig: plt.Figure, name: str) -> None:
    for suffix in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{suffix}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def scores_chart(results: dict, problems: int) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(13, 9.2), gridspec_kw={"width_ratios": [3.95, 3.35]})
    for i, (ax, model) in enumerate(zip(axes.flat, MODELS)):
        score, effects = results[(model, "all exams")]
        square(ax, model, score, effects, headers=i % 2 == 0)
    frame(fig, "Scores with a corrector and with five course excerpts, alone and together",
          "Each model's score in % of the maximum points on the same 241 parts. Corrector: the same model checks its "
          "first answer and hands in a corrected one.\nOn each arrow, the change in percentage points and its 95% "
          "interval. Blue: higher; red: lower; bold and coloured only where the interval excludes zero.",
          footer(problems), top=1.25, bottom=0.95, left=0.02, right=0.99)
    fig.subplots_adjust(hspace=0.12, wspace=0.05)
    save(fig, "2x2_scores")


def corrector_chart(results: dict, counts: dict, problems: int) -> None:
    """counts: {group: (parts, problems)}."""
    """The corrector's effect per group (rows) and model, without and with the excerpts (two columns per model)."""
    cmap = LinearSegmentedColormap.from_list("diverging", rag_figures.DIVERGING)
    step = 2.35  # from one model's pair of columns to the next
    y, rows_y, labels, headers, cells = 0.0, [], [], [], []
    for header, group, label in GROUPS:
        if header:
            y += 0.45
            headers.append((header, y))
            y += 0.55
        rows_y.append(y)
        labels.append(f"{label}\n{counts[group][0]} parts in {counts[group][1]} problems")
        for m, model in enumerate(MODELS):
            effects = results[(model, group)][1]
            cells += [(y, m * step, effects["corrector without excerpts"]),
                      (y, m * step + 1, effects["corrector with excerpts"])]
        y += 1
    fig, ax = plt.subplots(figsize=(15, 0.62 * y + 3.6))
    rag_figures.heat_cells(ax, cmap, 30.0, cells)
    for m, model in enumerate(MODELS):
        ax.text(m * step + 0.5, -1.25, model, ha="center", va="bottom", fontsize=LABEL, color=INK, fontweight="bold")
        for j, text in enumerate(("no excerpts", "five excerpts")):
            ax.text(m * step + j, -0.62, text, ha="center", va="bottom", fontsize=SMALL, color=SECONDARY)
    ax.set_xlim(-0.55, (len(MODELS) - 1) * step + 1.55)
    ax.set_ylim(y - 0.5, -1.4)
    ax.set_yticks(rows_y, labels)
    ax.set_xticks([])
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    for header, hy in headers:
        ax.annotate(header, xy=(0, hy), xycoords=("axes fraction", "data"), xytext=(-8, 0),
                    textcoords="offset points", ha="right", va="center", fontsize=LABEL, color=INK,
                    fontweight="bold")
    frame(fig, "Change in score with a corrector, without and with five course excerpts, by kind of part and by figure",
          "Score with the corrector minus score without, in percentage points, on the same first answers, and below it "
          "the 95% interval. Blue: higher with the corrector; red: lower.\nFramed and bold: the interval excludes "
          "zero, so the change is unlikely to come from the choice of problems. Rows with few problems have wide "
          "intervals.", footer(problems), top=1.55, bottom=0.95, left=0.22, right=0.99)
    save(fig, "2x2_corrector_by_group")


def overview_chart(results: dict, problems: int) -> None:
    """For the README: each model's change in score with RAG, the corrector or both, against the continuation only."""
    configurations = (("excerpts without corrector", "RAG", "#00b894"),
                      ("corrector without excerpts", "corrector", ORANGE),
                      ("both", "both", "#6a4ce2"))  # validated as a set, all pairs; the aqua needs the row labels
    fig, ax = plt.subplots(figsize=(9.5, 8.6))
    ticks, labels = [], []
    for m, model in enumerate(MODELS):
        score, effects = results[(model, "all exams")]
        top = m * (len(configurations) + 1.3)
        name = ax.text(-0.36, top - 0.9, model, transform=ax.get_yaxis_transform(), ha="left", va="center",
                       fontsize=LABEL + 1, color=INK, fontweight="bold")
        ax.annotate(f"{score[0]:.1f}% with the continuation only", xy=(1, 0.5), xycoords=name, xytext=(10, 0),
                    textcoords="offset points", ha="left", va="center", fontsize=NUMBER, color=SECONDARY,
                    bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1})
        for k, (name, label, color) in enumerate(configurations):
            y, e = top + k, effects[name]
            ax.plot([e["low"], e["high"]], [y, y], color=color, linewidth=3, solid_capstyle="round", zorder=2)
            ax.scatter([e["difference"]], [y], s=90, color=color, edgecolor=SURFACE, linewidth=2, zorder=3)
            ax.text(e["high"] + 0.35, y, f"{e['difference']:+.1f}", va="center", fontsize=NUMBER, color=INK)
            ticks.append(y)
            labels.append(f"+ {label}")
    ax.axvline(0, color=MUTED, linewidth=1.5, zorder=1)
    ax.set_yticks(ticks, labels, fontsize=LABEL, color=SECONDARY)
    ax.set_ylim(ticks[-1] + 0.7, -1.5)
    ax.set_xlim(-4, 12)
    ax.set_xlabel("Change in score against the continuation only, in percentage points", fontsize=LABEL,
                  color=INK, labelpad=8)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x", color=GRID, linewidth=1)
    ax.grid(axis="y", visible=False)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    frame(fig, "Change in score with RAG, the corrector or both",
          "All 241 parts of the ten exams, three runs, every configuration with the continuation. RAG: five passages "
          "of the\ncourse material in each request. Corrector: the model checks its first answer and writes the one "
          "handed in.\nDot: the change in percentage points; line: its 95% interval from resampling the "
          f"{problems} exam problems.",
          "First answers of 27-28 November, corrector asked on 8-9 December · graded by DeepSeek V4.1 Flash 1017 · "
          "changes\ncomputed from unrounded scores · the converted exam problems are not reviewed yet. The corrector "
          "rewrote the\nsame saved first answers, while RAG and both compare first answers written separately, so the "
          "corrector's\nintervals are narrower by design. Each interval belongs to one change against the "
          "continuation only;\nthe chart does not test RAG against the corrector.",
          top=1.75, bottom=1.95, left=0.25, right=0.97)
    save(fig, "harness_comparison")


def main() -> None:
    points, left, report = answer_points()
    groups = groups_of_parts(ROOT / "results/rag-full")
    problems = len({(info["exam"], info["problem"]) for info in report.parts.values()})
    results = {(model, group): compare_arms(points, report, model, groups[group])
               for model in MODELS for _, group, _ in GROUPS}

    print(f"the 2x2 on runs {RUNS[0]}-{RUNS[-1]}, {len(report.parts)} parts, {problems} problems")
    for rule, n in sorted(left.items()):
        print(f"  {rule}: {n}")
    score_rows, effect_rows = [], []
    for model in MODELS:
        for _, group, label in GROUPS:
            score, effects = results[(model, group)]
            score_rows.append({"model": model, "parts": group, "count": len(groups[group]),
                               **{arm: round(float(s), 1) for arm, s in zip(ARMS, score)}})
            effect_rows += [{"model": model, "parts": group, "effect": name,
                             **e} for name, e in effects.items()]
    print(f"\n{'model':<26}{'parts':<28}" + "".join(f"{arm:>13}" for arm in ARMS))
    for r in score_rows:
        print(f"{r['model']:<26}{r['parts'][:26]:<28}" + "".join(f"{r[arm]:>12.1f}%" for arm in ARMS))
    print(f"\n{'model':<26}{'effect, all parts':<30}{'change [95% interval]':>26}")
    for r in effect_rows:
        if r["parts"] == "all exams":
            print(f"{r['model']:<26}{r['effect']:<30}{r['difference']:>+12.1f} [{r['low']:+.1f}, {r['high']:+.1f}]")

    TABLES.mkdir(parents=True, exist_ok=True)
    for name, table in (("scores.csv", score_rows), ("effects.csv", effect_rows)):
        with (TABLES / name).open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
        print(f"-> {TABLES / name}")

    OUT.mkdir(parents=True, exist_ok=True)
    style()
    plt.rcParams["pdf.fonttype"] = 42  # text in the PDF stays text
    scores_chart(results, problems)
    counts = {group: (len(groups[group]), len({(report.parts[p]["exam"], report.parts[p]["problem"])
                                                for p in groups[group]})) for _, group, _ in GROUPS}
    corrector_chart(results, counts, problems)
    overview_chart(results, problems)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
