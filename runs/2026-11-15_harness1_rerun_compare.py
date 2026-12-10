"""Harness 1 on every answer: each model's score with its first request alone and with the continuation.

    uv run python runs/2026-11-15_harness1_rerun_compare.py [--charts docs/results/figures/harness-1]
    uv run python runs/2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing   # the 241 parts of v3

In the night run of 14 Nov (runs/2026-11-14_harness1_rerun.sh, results/harness-1/rerun) every model answered every
part with one continuation in mode conclude: Gemma 4 31B, Apertus v1.5 70B and Qwen 3.6 35B in two runs, Kimi K2.7,
GLM-5.3 Flash and DeepSeek V4.1 Flash in one. "Before" is the first request of each answer alone, which ran under
v2's conditions: for an answer that needed the continuation it is the file in results/harness-1/rerun-request1 with
its own grade, for any other answer the answer itself. "After" is the answer as the run left it. Both sides are the
same answers, made under the same server load and graded by DeepSeek-V4.1-Flash-1017 shown the figures, so the
difference is the tool's and not that of a second try or a faster server.

Writes results/harness-1/rerun-compare/:

    before/<model>/, after/<model>/
                  one report per model, laid out like v2's (items.csv, answers.csv, selection.json), so that
                  analysis.Report scores each model over its own number of runs as v2 was scored: every part counts
                  in each run and an empty answer scores 0. An answer the grader failed on is left out on both sides.
    scores.csv    score before and after on all parts, the parts without figures and those with figures, and the
                  difference with its 95% paired bootstrap interval over the problems
    summary.csv   per model: the answers that finished and those left empty, and the points earned, before and after
    finish.csv    per model and run, how the answers ended
    answers.csv   the answers that needed the continuation: group, points before and after, seconds
    gains.csv     per model and group, the points gained

Each answer falls in one group, from its answer file: finished in request 1, finished after the continuation, cut
off again while writing (the continuation was stopped by its time limit, and what it wrote is graded), stopped at the
token limit, or still empty. Prints a summary; IDs and numbers only, no exam text.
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

import analysis
from analysis import Report

GRADER = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017"
# DeepSeek answered under the name the server gave it on 11 Nov; it is listed under its name of v2
RENAMED = {GRADER: "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash"}
H = ROOT / "results/harness-1"
GROUPS = ("finished in request 1", "finished after the continuation", "cut off again while writing",
          "stopped at the token limit", "still empty")
ORDER = ["Kimi K2.7", "GLM-5.3 Flash", "DeepSeek V4.1 Flash", "Gemma 4 31B", "Qwen 3.6 35B", "Apertus v1.5 70B"]


def key(row: dict) -> tuple[str, str, str, str]:
    return row["solver_model"], str(row["run"]), row["exam_id"], row["item_id"]


def renamed(rows: list[dict]) -> list[dict]:
    for r in rows:
        r["solver_model"] = RENAMED.get(r["solver_model"], r["solver_model"])
    return rows


def read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def grades(report: Path) -> dict[tuple, dict]:
    """A report's grades by the grader shown the figures, per answer."""
    rows = [r for r in read(report / "items.csv")
            if (r["grader_model"], r["grader_images"], r["stale"]) == (GRADER, "True", "")]
    return {key(r): r for r in renamed(rows)}


def group(answer: dict) -> str:
    if not answer["answer"].strip():
        return GROUPS[3] if answer["finish_reason"] == "length" else GROUPS[4]
    if answer["finish_reason"] == "length":
        return GROUPS[3]
    if answer.get("first_finish_reason", answer["finish_reason"]) != "time":
        return GROUPS[0]
    return GROUPS[1] if answer["finish_reason"] == "stop" else GROUPS[2]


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
    parser.add_argument("--exclude-exam", action="append", default=[], metavar="SUBJECT",
                        help="leave out the exams of this subject, such as physik-bauing to compare with baseline v3, "
                             "which leaves out physics; the results then go into rerun-compare-without-<subjects>/")
    args = parser.parse_args()
    out = H / ("rerun-compare" + "".join(f"-without-{subject}" for subject in args.exclude_exam))

    def kept(exam_id: str) -> bool:
        return not any(exam_id.startswith(subject + "_") for subject in args.exclude_exam)

    # every answer of the run, and how it ended
    answers: dict[tuple, dict] = {}
    for path in sorted(glob.glob(str(H / "rerun/*/answers/*/run*/*.json"))):
        if path.endswith(".partial.json"):
            continue
        a = json.loads(Path(path).read_text(encoding="utf-8"))
        if not kept(a["exam_id"]):
            continue
        answers[RENAMED.get(a["model"], a["model"]), str(a["run"]), a["exam_id"], a["item_id"]] = {
            "group": group(a), "continued": a.get("first_finish_reason") == "time", "seconds": a["seconds"],
            "empty": not a["answer"].strip(),
            "seconds_request1": (a.get("rounds") or [a])[0]["seconds"]}
    continued = [k for k, info in answers.items() if info["continued"]]

    # before and after, answer by answer; an answer graded on one side only is left out on both
    report = _report(H / "rerun")
    after, first = ({k: r for k, r in grades(path).items() if kept(k[2])}
                    for path in (report, _report(H / "rerun-request1")))
    one_sided = {k for k in continued if (k in after) != (k in first)}
    for k in sorted(one_sided):
        print(f"left out on both sides, graded {'before' if k in first else 'after'} only: "
              f"{analysis.short(k[0])} run {k[1]} {k[2]} {k[3]}")
    sides = {"before": [first[k] if answers[k]["continued"] else r for k, r in after.items() if k not in one_sided],
             "after": [r for k, r in after.items() if k not in one_sided]}

    # one report per model and side
    arrived = [r for r in renamed(read(report / "answers.csv")) if kept(r["exam_id"])]
    reports: dict[str, dict[str, Report]] = {"before": {}, "after": {}}
    for side, rows in sides.items():
        for model in sorted({r["solver_model"] for r in rows}):
            folder = out / side / model.split("/")[-1]
            folder.mkdir(parents=True, exist_ok=True)
            _write(folder / "items.csv", [r for r in rows if r["solver_model"] == model])
            _write(folder / "answers.csv", [r for r in arrived if r["solver_model"] == model])
            shutil.copy2(report / "selection.json", folder / "selection.json")
            reports[side][analysis.short(model)] = Report(folder)

    # scores
    rng = np.random.default_rng(analysis.SEED)
    score_rows = []
    for model in ORDER:
        before, now = reports["before"][model], reports["after"][model]
        parts = list(now.parts)
        subsets = {"all parts": parts, "without figures": [p for p in parts if not now.parts[p]["figures"]],
                   "with figures": [p for p in parts if now.parts[p]["figures"]]}
        for name, subset in subsets.items():
            sb, sa = before.score(model, subset), now.score(model, subset)
            d = paired(before, now, model, subset, rng)
            score_rows.append({"model": model, "runs": now.runs, "parts": name,
                               "before": round(sb[0], 1), "after": round(sa[0], 1),
                               "before_low": round(sb[1], 1), "before_high": round(sb[2], 1),
                               "after_low": round(sa[1], 1), "after_high": round(sa[2], 1),
                               "difference": round(d[0], 1), "difference_low": round(d[1], 1),
                               "difference_high": round(d[2], 1)})
    _write(out / "scores.csv", score_rows)

    # answers and points before and after, per model over its runs. Before, an answer that needed the continuation
    # had not finished, and was empty if its first request had written nothing.
    summary_rows = []
    for model in ORDER:
        mine = {k: info for k, info in answers.items() if analysis.short(k[0]) == model}
        cut = [k for k, info in mine.items() if info["continued"]]
        points = {side: reports[side][model].outcome(model, list(reports[side][model].parts)) for side in reports}
        score = next(r for r in score_rows if (r["model"], r["parts"]) == (model, "all parts"))
        summary_rows.append({
            "model": model, "runs": score["runs"], "answers": len(mine),
            "finished_before": sum(info["group"] == GROUPS[0] for info in mine.values()),
            "finished_after": sum(info["group"] in GROUPS[:2] for info in mine.values()),
            "empty_before": sum(info["empty"] for k, info in mine.items() if not info["continued"])
                            + sum(k in first and first[k]["answer_chars"] == "0" for k in cut),
            "empty_after": sum(info["empty"] for info in mine.values()),
            "points_before": points["before"]["earned"], "points_after": points["after"]["earned"],
            "max_points": points["after"]["max"], "score_before": score["before"], "score_after": score["after"]})
    _write(out / "summary.csv", summary_rows)

    # how the answers ended, per model and run
    finish_rows = []
    for model in ORDER:
        runs = sorted({k[1] for k in answers if analysis.short(k[0]) == model})
        for run in [*runs, "all"] if len(runs) > 1 else runs:
            count = Counter(info["group"] for k, info in answers.items()
                            if analysis.short(k[0]) == model and run in (k[1], "all"))
            total = sum(count.values())
            finished = count[GROUPS[0]] + count[GROUPS[1]]
            finish_rows.append({"model": model, "run": run, "answers": total, **{g: count[g] for g in GROUPS},
                                "finished_request1_percent": round(100 * count[GROUPS[0]] / total, 1),
                                "finished_percent": round(100 * finished / total, 1)})
    _write(out / "finish.csv", finish_rows)

    # the answers that needed the continuation
    answer_rows = []
    for k in sorted(continued):
        model, run, exam, item = k
        b, a = first.get(k), after.get(k)
        answer_rows.append({"model": analysis.short(model), "run": run, "exam_id": exam, "item_id": item,
                            "group": answers[k]["group"], "max_points": float((a or b)["max_points"]),
                            "points_before": float(b["points"]) if b else "", "points_after": float(a["points"]) if a else "",
                            "chars_before": int(b["answer_chars"]) if b else "",
                            "seconds_request1": round(answers[k]["seconds_request1"]),
                            "seconds": round(answers[k]["seconds"]), "left_out": "yes" if k in one_sided else ""})
    _write(out / "answers.csv", answer_rows)

    # per group, the points gained as a share of the model's maximum over its runs, so that a model's groups add up
    # to its difference on all parts
    gain_rows = []
    for model in ORDER:
        total = reports["after"][model].outcome(model, list(reports["after"][model].parts))["max"]
        for g in GROUPS[1:]:
            rows = [r for r in answer_rows if (r["model"], r["group"]) == (model, g) and not r["left_out"]]
            if rows:
                gained = sum(r["points_after"] - r["points_before"] for r in rows)
                gain_rows.append({"model": model, "group": g, "answers": len(rows),
                                  "empty_before": sum(r["chars_before"] == 0 for r in rows),
                                  "max_points": sum(r["max_points"] for r in rows),
                                  "points_before": sum(r["points_before"] for r in rows),
                                  "points_after": sum(r["points_after"] for r in rows),
                                  "gain_points": gained, "gain_percent_of_all": round(100 * gained / total, 2)})
    _write(out / "gains.csv", gain_rows)

    print(f"{'model':<20} {'runs':>4} {'parts':<16} {'before':>7} {'after':>7} {'diff [95% interval]':>22}")
    for r in score_rows:
        print(f"{r['model']:<20} {r['runs']:>4} {r['parts']:<16} {r['before']:>7} {r['after']:>7} "
              f"{r['difference']:>+7} [{r['difference_low']:+.1f}, {r['difference_high']:+.1f}]")
    print()
    print(f"{'model':<20} {'run':>3} {'n':>4} {'req 1':>6} {'cont.':>6} {'cut':>5} {'tokens':>6} {'empty':>5} "
          f"{'req 1 %':>8} {'finished %':>10}")
    for r in finish_rows:
        print(f"{r['model']:<20} {r['run']:>3} {r['answers']:>4} {r[GROUPS[0]]:>6} {r[GROUPS[1]]:>6} {r[GROUPS[2]]:>5} "
              f"{r[GROUPS[3]]:>6} {r[GROUPS[4]]:>5} {r['finished_request1_percent']:>8} {r['finished_percent']:>10}")
    print()
    print(f"{'model':<20} {'group':<32} {'n':>4} {'empty':>5} {'max':>7} {'before':>7} {'after':>7} {'gain':>7} "
          f"{'% of all':>8}")
    for r in gain_rows:
        print(f"{r['model']:<20} {r['group']:<32} {r['answers']:>4} {r['empty_before']:>5} {r['max_points']:>7.1f} "
              f"{r['points_before']:>7.1f} {r['points_after']:>7.1f} {r['gain_points']:>+7.1f} "
              f"{r['gain_percent_of_all']:>+8.2f}")
    print()
    print(f"{'model':<20} {'n':>4} {'finished':>12} {'empty':>10} {'points':>18} {'max':>7}")
    for r in summary_rows:
        print(f"{r['model']:<20} {r['answers']:>4} {r['finished_before']:>5} -> {r['finished_after']:<4} "
              f"{r['empty_before']:>4} -> {r['empty_after']:<3} {r['points_before']:>8.2f} -> {r['points_after']:<8.2f} "
              f"{r['max_points']:>7.1f}")
    total = {c: sum(r[c] for r in summary_rows) for c in ("answers", "finished_before", "finished_after",
                                                         "empty_before", "empty_after")}
    print(f"all six: {total}")
    print(f"-> {out}")
    if args.charts:
        charts(summary_rows, finish_rows, args.charts)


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


def charts(summary_rows: list[dict], finish_rows: list[dict], folder: Path) -> None:
    """rerun_before_after.png: for each model, the share of its answers that finished and its score on all parts,
    with the first request alone and with the continuation. rerun_finish.png: how each model's answers ended."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle

    from analysis import (
        BLUE,
        EMPTY,
        GRID,
        INK,
        LABEL,
        MISSING,
        MUTED,
        NUMBER,
        RAMP,
        SECONDARY,
        SURFACE,
        frame,
        ink_for,
    )
    analysis.style()
    folder.mkdir(parents=True, exist_ok=True)
    summary = {r["model"]: r for r in summary_rows}
    names = [f"{m}  ({summary[m]['runs']} run{'s' * (summary[m]['runs'] > 1)})" for m in ORDER]
    footer = ("Night of 14 Nov · 278 questions in each run · problems not yet reviewed · first request under v2's "
              "conditions: 48,000 tokens, 590 s\n(290 s for Gemma and Apertus), then, if the request timed out, one "
              "continuation that asks for the final answer, with the same time limit")

    # before and after: the answers that finished, and the score
    panels = [("Answers the model finished, % of its answers", "{:.0f}%",
               lambda r: (100 * r["finished_before"] / r["answers"], 100 * r["finished_after"] / r["answers"])),
              ("Score on all questions, % of the maximum points", "{:.1f}%",
               lambda r: (r["score_before"], r["score_after"]))]
    fig, axes = plt.subplots(1, 2, figsize=(12, 0.6 * len(ORDER) + 3.6), sharey=True)
    for ax, (title, number, values) in zip(axes, panels, strict=True):
        for y, model in enumerate(ORDER):
            before, after = values(summary[model])
            side = 1 if after >= before else -1  # the label of each value goes on its own side of the pair
            ax.plot([before, after], [y, y], color=GRID, linewidth=5, solid_capstyle="round", zorder=1)
            ax.scatter([after], [y], s=90, color=BLUE, edgecolor=SURFACE, linewidth=1.8, zorder=3)
            ax.scatter([before], [y], s=170, facecolor="none", edgecolor=MUTED, linewidth=2, zorder=4)
            ax.text(before - side * 4.5, y, number.format(before), ha="right" if side > 0 else "left", va="center",
                    fontsize=NUMBER, color=SECONDARY)
            ax.text(after + side * 3.5, y, number.format(after), ha="left" if side > 0 else "right", va="center",
                    fontsize=NUMBER, color=INK)
        ax.set_title(title, pad=12)
        ax.set_xlim(0, 119)
        ax.set_xticks(range(0, 101, 20))
        ax.spines["bottom"].set_bounds(0, 100)
        ax.xaxis.grid(True, color=GRID, linewidth=1)
        ax.set_axisbelow(True)
        ax.spines["left"].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(range(len(ORDER)), names)
    axes[0].set_ylim(len(ORDER) - 0.5, -0.5)
    handles = [plt.Line2D([], [], marker="o", linestyle="", markersize=12, markerfacecolor="none",
                          markeredgecolor=MUTED, markeredgewidth=2),
               plt.Line2D([], [], marker="o", linestyle="", markersize=9, color=BLUE)]
    fig.legend(handles, ["without: the first request alone, under v2's conditions", "with: the same answer with the continuation"],
               ncol=2, frameon=False, fontsize=LABEL, loc="upper left",
               bbox_to_anchor=(0.005, 1 - 1.05 / fig.get_figheight()))
    frame(fig, "Answers finished and score, without and with the continuation",
          "Both configurations are scored on the same initial model responses of one night.",
          footer + ";\ngraded by DeepSeek V4.1 Flash given the figures. An answer finished when the model ended "
          "it by itself, before the time limit.", top=2.15, bottom=1.25, left=0.225)
    fig.subplots_adjust(wspace=0.06)
    fig.savefig(folder / "rerun_before_after.png", dpi=200, bbox_inches="tight")
    plt.close(fig)

    # how the answers ended
    finish = {r["model"]: r for r in finish_rows if r["run"] == "all" or summary[r["model"]]["runs"] == 1}
    colors = dict(zip(GROUPS, [RAMP[1], BLUE, RAMP[10], MISSING, EMPTY], strict=True))
    labels = {GROUPS[0]: "finished in the first request", GROUPS[1]: "finished after the continuation",
              GROUPS[2]: "timed out again while writing the continuation (graded on what it wrote)",
              GROUPS[3]: "stopped at the token limit", GROUPS[4]: "still empty after the continuation"}
    shown = [g for g in GROUPS if any(finish[m][g] for m in ORDER)]
    fig, ax = plt.subplots(figsize=(12, 0.6 * len(ORDER) + 3.3))
    for y, model in enumerate(ORDER):
        r, left = finish[model], 0.0
        for g in shown:
            width = 100 * r[g] / r["answers"]
            if not width:
                continue
            ax.barh(y, width, left=left, height=0.62, color=colors[g], edgecolor=SURFACE, linewidth=1.5)
            if width >= 3.5:
                ax.text(left + width / 2, y, f"{width:.0f}", ha="center", va="center", fontsize=NUMBER,
                        color=ink_for(colors[g]))
            left += width
        ax.text(101.5, y, f"{r['finished_percent']:.1f}% finished", va="center", fontsize=NUMBER, color=SECONDARY)
    ax.set_yticks(range(len(ORDER)), names)
    ax.set_ylim(len(ORDER) - 0.5, -0.5)
    ax.set_xlim(0, 122)
    ax.set_xticks(range(0, 101, 20))
    ax.spines["bottom"].set_bounds(0, 100)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel("share of the model's answers, %", x=50 / 122)
    fig.legend([Rectangle((0, 0), 1, 1, color=colors[g]) for g in shown], [labels[g] for g in shown], ncol=2,
               frameon=False, fontsize=LABEL, loc="upper left", bbox_to_anchor=(0.005, 1 - 1.0 / fig.get_figheight()),
               handlelength=1.6, columnspacing=1.5)
    frame(fig, "How each model's answers ended with the continuation",
          "Every model answered every question; an answer that timed out got one continuation.",
          footer + ".", top=2.0, bottom=1.25)
    fig.savefig(folder / "rerun_finish.png", dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"-> {folder}: rerun_before_after.png, rerun_finish.png")


if __name__ == "__main__":
    main()
