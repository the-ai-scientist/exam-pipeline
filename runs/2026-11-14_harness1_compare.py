"""Harness 1 before and after: the scores of baseline v2 against v2 with the continuation tool, model by model.

    uv run python runs/2026-11-14_harness1_compare.py [--charts docs/archive/figures/harness-1]

The night run of 12 Nov (runs/2026-11-12_harness_cutoffs.sh, results/harness-1/full) asked again, with one
continuation in mode conclude, the 429 answers of v2 that were cut off at the time limit. Every other answer of v2 is
the same before and after. The answers that changed are graded by DeepSeek-V4.1-Flash-1017 shown the figures on both
sides: before, v2's own answers graded again (runs/2026-11-14_harness1_before.sh, results/harness-1/before), and
after, the new answers. The other answers keep v2's grade by DeepSeek-V4.1-Flash, the grader's name before the server
renamed it. DeepSeek's own answers of the night run, made under the new name, count as DeepSeek's answers.

Writes two reports laid out like v2's, results/harness-1/compare/before and .../after (items.csv, answers.csv,
selection.json), so that analysis.Report scores them exactly as v2 was scored: every part a model was given counts in
both runs, an empty answer scores 0, an answer the grader failed on is left out. Then, per model:

    scores.csv    score before and after on all parts, the parts without figures and those with figures, and the
                  difference with its 95% paired bootstrap interval over the problems
    answers.csv   the 429 answers asked again: group, points before and after, seconds and requests (IDs and numbers)

Each answer asked again falls in one group, from the night run's answer file: finished in the first request (the
server answered faster than during v2, which a third run would also have shown: not the tool's merit), finished after
the continuation (the tool's merit), cut off again while writing (written, but stopped by the time limit in the
continuation), stopped at the token limit, or still empty. Prints a summary; IDs and numbers only, no exam text.
"""
import argparse
import csv
import glob
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis  # noqa: E402
from analysis import Report  # noqa: E402

OLD = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash"  # the grader of v2, and DeepSeek's name in v2
NEW = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017"  # the same model's name on the server since 11 Nov
V2 = ROOT / "results/v2/_reports/11-exams"
H = ROOT / "results/harness-1"
GROUPS = ("finished in request 1 within v2's limit", "finished in request 1 after v2's limit",
          "finished after the continuation", "cut off again while writing", "stopped at the token limit", "still empty")
# v2's time limit per model, in seconds: 290 for the two models CSCS ends after five minutes, 590 for the others
V2_LIMIT = {"Gemma 4 31B": 290, "Apertus v1.5 70B": 290}
ORDER = ["Kimi K2.7", "GLM-5.3 Flash", "DeepSeek V4.1 Flash", "Gemma 4 31B", "Qwen 3.6 35B", "Apertus v1.5 70B"]


def key(row: dict) -> tuple[str, str, str, str]:
    return row["solver_model"], str(row["run"]), row["exam_id"], row["item_id"]


def grade_rows(report: Path, grader: str) -> list[dict]:
    """A report's rows for the grader shown the figures, DeepSeek's answers under its name of v2."""
    with (report / "items.csv").open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if (r["grader_model"], r["grader_images"], r["stale"]) == (grader, "True", "")]
    for r in rows:
        r["solver_model"] = OLD if r["solver_model"] == NEW else r["solver_model"]
    return rows


def group(answer: dict, model: str) -> str:
    first = answer.get("first_finish_reason", answer["finish_reason"])
    if first == "stop":
        seconds = (answer.get("rounds") or [answer])[0]["seconds"]
        return GROUPS[0] if seconds <= V2_LIMIT.get(model, 590) else GROUPS[1]
    if first == "time" and answer["finish_reason"] == "stop":
        return GROUPS[2]
    if not answer["answer"].strip():
        return GROUPS[4] if answer["finish_reason"] == "length" else GROUPS[5]
    return GROUPS[3] if answer["finish_reason"] == "time" else GROUPS[4]


def write_report(folder: Path, rows: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "items.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for name in ("answers.csv", "selection.json"):
        shutil.copy2(V2 / name, folder / name)


def paired(before: Report, after: Report, model: str, subset: list, rng: np.random.Generator) -> tuple:
    """Score after minus score before on the same draws of problems: (difference, low, high)."""
    sb, sa = before._by_problem(model, subset, False), after._by_problem(model, subset, False)
    keys = sorted(set(sb) | set(sa))
    gb, tb = (np.array([sb[k][i] if k in sb else 0.0 for k in keys]) for i in (0, 1))
    ga, ta = (np.array([sa[k][i] if k in sa else 0.0 for k in keys]) for i in (0, 1))
    draws = rng.integers(0, len(keys), size=(analysis.DRAWS, len(keys)))
    diff = 100 * (ga[draws].sum(1) / ta[draws].sum(1) - gb[draws].sum(1) / tb[draws].sum(1))
    low, high = np.percentile(diff, [2.5, 97.5])
    return 100 * (ga.sum() / ta.sum() - gb.sum() / tb.sum()), float(low), float(high)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--charts", type=Path, help="also draw the charts into this folder")
    args = parser.parse_args()
    out = H / "compare"

    # the answers asked again, and their group
    asked: dict[tuple, dict] = {}
    for path in sorted(glob.glob(str(H / "full/*/answers/*/run*/*.json"))):
        if path.endswith(".partial.json"):
            continue
        a = json.loads(Path(path).read_text(encoding="utf-8"))
        model = OLD if a["model"] == NEW else a["model"]
        asked[model, str(a["run"]), a["exam_id"], a["item_id"]] = {
            "group": group(a, analysis.short(model)), "seconds": a["seconds"], "requests": len(a.get("rounds") or [0])}
    if len(asked) != 429:
        sys.exit(f"{len(asked)} answers in results/harness-1/full, not the 429 of the night run.")

    v2 = grade_rows(V2, OLD)
    reports = {}
    for side in ("before", "after"):
        new = {key(r): r for r in grade_rows(_report(H / ("before" if side == "before" else "full")), NEW)}
        missing = [k for k in asked if k not in new]
        if missing:
            print(f"{side}: {len(missing)} answers asked again have no grade; they are left out of the score")
        rows = [r for r in v2 if key(r) not in asked] + [new[k] for k in asked if k in new]
        write_report(out / side, rows)
        reports[side] = (Report(out / side), new)
    (before, grades_before), (after, grades_after) = reports["before"], reports["after"]

    # answer by answer
    answer_rows = []
    for k, info in sorted(asked.items()):
        model, run, exam, item = k
        b, a = grades_before.get(k), grades_after.get(k)
        answer_rows.append({"model": analysis.short(model), "run": run, "exam_id": exam, "item_id": item,
                            "group": info["group"], "max_points": float((a or b)["max_points"]),
                            "points_before": float(b["points"]) if b else "", "points_after": float(a["points"]) if a else "",
                            "seconds": round(info["seconds"]), "requests": info["requests"]})
    _write(out / "answers.csv", answer_rows)

    # scores
    parts = list(before.parts)
    subsets = {"all parts": parts, "without figures": [p for p in parts if not before.parts[p]["figures"]],
               "with figures": [p for p in parts if before.parts[p]["figures"]]}
    rng = np.random.default_rng(analysis.SEED)
    score_rows = []
    for model in ORDER:
        for name, subset in subsets.items():
            sb, sa = before.score(model, subset), after.score(model, subset)
            d = paired(before, after, model, subset, rng)
            score_rows.append({"model": model, "parts": name, "before": round(sb[0], 1), "after": round(sa[0], 1),
                               "before_low": round(sb[1], 1), "before_high": round(sb[2], 1),
                               "after_low": round(sa[1], 1), "after_high": round(sa[2], 1),
                               "difference": round(d[0], 1), "difference_low": round(d[1], 1),
                               "difference_high": round(d[2], 1)})
    _write(out / "scores.csv", score_rows)

    # where the gain comes from: per group, the points gained as a share of all the model's points (both runs), so
    # that the groups of a model add up to its difference on all parts
    gain_rows = []
    for model in ORDER:
        total = after.outcome(model, parts)["max"]
        for g in GROUPS:
            rows = [r for r in answer_rows if (r["model"], r["group"]) == (model, g)]
            if rows:
                gained = sum((r["points_after"] or 0) - (r["points_before"] or 0) for r in rows)
                gain_rows.append({"model": model, "group": g, "answers": len(rows),
                                  "max_points": sum(r["max_points"] for r in rows),
                                  "points_before": sum(r["points_before"] or 0 for r in rows),
                                  "points_after": sum(r["points_after"] or 0 for r in rows),
                                  "gain_points": gained, "gain_percent_of_all": round(100 * gained / total, 2)})
    _write(out / "gains.csv", gain_rows)

    print(f"{'model':<20} {'parts':<16} {'before':>7} {'after':>7} {'diff [95% interval]':>22}")
    for r in score_rows:
        print(f"{r['model']:<20} {r['parts']:<16} {r['before']:>7} {r['after']:>7} "
              f"{r['difference']:>+7} [{r['difference_low']:+.1f}, {r['difference_high']:+.1f}]")
    print()
    print(f"{'model':<20} {'group':<40} {'n':>4} {'max':>7} {'before':>7} {'after':>7} {'gain':>7} {'% of all':>8}")
    for r in gain_rows:
        print(f"{r['model']:<20} {r['group']:<40} {r['answers']:>4} {r['max_points']:>7.1f} {r['points_before']:>7.1f} "
              f"{r['points_after']:>7.1f} {r['gain_points']:>+7.1f} {r['gain_percent_of_all']:>+8.2f}")
    print(Counter(r["group"] for r in answer_rows))
    print(f"-> {out}")
    if args.charts:
        charts(score_rows, gain_rows, args.charts)


def _report(results: Path) -> Path:
    """The newest report folder of a results folder."""
    found = sorted((results / "_reports").glob("*/items.csv"), key=lambda p: p.stat().st_mtime)
    if not found:
        sys.exit(f"No report in {results}; run its script first.")
    return found[-1].parent


def _write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def charts(score_rows: list[dict], gain_rows: list[dict], folder: Path) -> None:
    """before_after.png: each model's score on all parts in v2 and with harness 1. gain.png: where each model's gain
    comes from, per group of answers asked again."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    from analysis import (
        BLUE,
        GRID,
        LABEL,
        MUTED,
        NUMBER,
        RAMP,
        SECONDARY,
        SMALL,
        SURFACE,
        frame,
        ink_for,
    )
    analysis.style()
    folder.mkdir(parents=True, exist_ok=True)
    footer = ("2 runs · 278 parts · problems are unreviewed drafts · graded by DeepSeek V4.1 Flash shown the figures; "
              "the 429 answers asked again,\nbefore and after, by its renamed version DeepSeek-V4.1-Flash-1017, so "
              "\"baseline v2\" differs slightly from v2's published scores")

    # before and after
    scores = {r["model"]: r for r in score_rows if r["parts"] == "all parts"}
    fig, ax = plt.subplots(figsize=(12, 0.6 * len(ORDER) + 3.0))
    for y, model in enumerate(ORDER):
        r = scores[model]
        ax.plot([r["before"], r["after"]], [y, y], color=GRID, linewidth=5, solid_capstyle="round", zorder=1)
        ax.scatter([r["after"]], [y], s=90, color=BLUE, edgecolor=SURFACE, linewidth=1.8, zorder=3)
        ax.scatter([r["before"]], [y], s=170, facecolor="none", edgecolor=MUTED, linewidth=2, zorder=4)
        ax.text(max(r["before"], r["after"]) + 2.5, y,
                f"{r['difference']:+.1f}  ({r['difference_low']:+.1f} to {r['difference_high']:+.1f})",
                va="center", fontsize=NUMBER, color=SECONDARY)
    ax.set_yticks(range(len(ORDER)), ORDER)
    ax.set_ylim(len(ORDER) - 0.5, -0.5)
    ax.set_xlim(0, 112)
    ax.set_xticks(range(0, 101, 20))
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("score on all parts, % of the maximum points")
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=12, markerfacecolor="none",
                          markeredgecolor=MUTED, markeredgewidth=2),
               plt.Line2D([], [], marker="o", linestyle="", markersize=9, color=BLUE)]
    fig.legend(handles, ["baseline v2", "v2 with harness 1 (the cut-off answers asked again with the continuation tool)"],
               ncol=2, frameon=False, fontsize=LABEL, loc="upper left",
               bbox_to_anchor=(0.005, 1 - 1.05 / fig.get_figheight()))
    frame(fig, "Score of each model before and after the continuation tool",
          "Only the 429 answers that v2 lost to the time limit were asked again; every other answer is the same.",
          footer + "\nThe number is the difference in points of the score, with its 95% paired bootstrap interval "
          "over the problems (2,000 draws); it does not cover the variation between runs.", top=1.5, bottom=1.35)
    fig.savefig(folder / "before_after.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # where the gain comes from
    shown = GROUPS[:4]  # the other two groups gained nothing
    colors = [SURFACE, RAMP[2], BLUE, RAMP[10]]
    labels = ["finished in the first request within v2's limit, as a plain repeat of v2 could have (not the tool)",
              "finished in the first request after v2's limit of 590 s (RCP, now 880 s)",
              "finished after the continuation",
              "cut off again while writing the continuation, graded on what it wrote"]
    gain = {(r["model"], r["group"]): max(r["gain_percent_of_all"], 0.0) for r in gain_rows}
    fig, ax = plt.subplots(figsize=(12, 0.6 * len(ORDER) + 3.6))
    for y, model in enumerate(ORDER):
        left = 0.0
        for k, g in enumerate(shown):
            width = gain.get((model, g), 0.0)
            if not width:
                continue
            ax.barh(y, width, left=left, height=0.62, color=colors[k], edgecolor=MUTED if k == 0 else SURFACE,
                    hatch="///" if k == 0 else None, linewidth=1 if k == 0 else 1.5)
            if width >= 1.2:
                ax.text(left + width / 2, y, f"{width:.0f}", ha="center", va="center", fontsize=NUMBER,
                        color=SECONDARY if k == 0 else ink_for(colors[k]),
                        bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1} if k == 0 else None)
            left += width
        ax.text(left + 0.6, y, f"+{scores[model]['difference']:.1f}", va="center", fontsize=NUMBER, color=SECONDARY)
    ax.set_yticks(range(len(ORDER)), ORDER)
    ax.set_ylim(len(ORDER) - 0.5, -0.5)
    ax.set_xlim(0, max(r["difference"] for r in scores.values()) + 4)
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("points of the score on all parts gained by the answers asked again")
    handles = [Rectangle((0, 0), 1, 1, facecolor=SURFACE, edgecolor=MUTED, hatch="///")] + \
              [Rectangle((0, 0), 1, 1, color=c) for c in colors[1:]]
    fig.legend(handles, labels, ncol=1, frameon=False, fontsize=SMALL + 1, loc="upper left",
               bbox_to_anchor=(0.005, 1 - 1.3 / fig.get_figheight()), handlelength=1.6)
    lucky = sum(r["gain_points"] for r in gain_rows if r["group"] == GROUPS[0])
    total = sum(r["gain_points"] for r in gain_rows)
    frame(fig, "Where the gain of each model comes from",
          f"Summed over the six models, {100 * lucky / total:.0f}% of the gain came from answers that finished within "
          "v2's limit in the first request,\nwhich a plain repeat of v2 could also have produced.",
          footer + "\nNegative contributions (half a point of Apertus) are drawn as 0.", top=2.75, bottom=1.6)
    fig.savefig(folder / "gain.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"-> {folder}: before_after.png, gain.png")


if __name__ == "__main__":
    main()
