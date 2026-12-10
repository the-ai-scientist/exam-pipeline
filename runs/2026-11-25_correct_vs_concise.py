"""The correct strategy (a proposer, then a corrector) against one request, both with concise, part by part: the four
models of v3 on the same parts, two runs each, every answer graded by DeepSeek V4.1 Flash 1017 shown the figures.

    uv run python runs/2026-11-25_correct_vs_concise.py

Only the parts graded in all four runs of every model count, so that each model is compared on the same parts with
both harnesses. The difference of a model is its mean over correct's two runs minus its mean over concise's, in points
of 100; its 95% interval comes from a paired bootstrap over the problems, as in analysis.py, and shows how much the
difference depends on which problems are in the benchmark, not the variation between runs, which the two runs of
each harness show instead.

The proposer of correct gets the same messages as a concise answer, so concise's answers stand in for the proposals,
which are not graded: the difference is what the corrector adds, plus the variation between runs.

Writes into the correct report's analysis folder: correct_vs_concise.png (the score of each run),
correct_by_exam.png (the difference per exam), correct_vs_concise.csv (the numbers behind them) and
correct_answers.csv (per model and run: empty and cut-off answers, who handed the answer in, time and length).
"""
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap

from analysis import (
    BLUE,
    GRID,
    LABEL,
    MUTED,
    NUMBER,
    SECONDARY,
    SMALL,
    SURFACE,
    frame,
    ink_for,
    style,
)

V3 = ROOT / "results/v3"
GRADER = "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images"
OUT = V3 / f"_reports/10-exams~correct+concise/analysis/{GRADER}"
HARNESSES = ("concise", "correct")
SUFFIX = {"concise": "~bare+concise-images", "correct": "~correct+concise-images"}
MODELS = {"DeepSeek V4.1 Flash 1017": "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017",
          "Qwen 3.6 35B": "RCP-AIaaS_Qwen_Qwen3.6-35B-A3B",
          "Gemma 4 31B": "CSCS-Inference_google_gemma-4-31B-it",
          "Apertus v1.5 70B": "CSCS-Inference_swiss-ai_Apertus-v1.5-70B"}
RUNS = ("run1", "run2")
DRAWS, SEED = 2000, 0
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]
FOOTER = ("2 runs each · same parts for both harnesses · graded by DeepSeek V4.1 Flash 1017 with the figures · "
          "problems are unreviewed drafts")


def points(model: str, harness: str, run: str) -> dict[tuple[str, str], tuple[float, float]]:
    """(exam, item): (points, maximum) of one model's run, from the grade files."""
    found = {}
    for path in V3.glob(f"*/grades/{GRADER}/{MODELS[model]}{SUFFIX[harness]}/{run}/*.json"):
        grade = json.loads(path.read_text())
        found[(grade["exam_id"], grade["item_id"])] = (grade["points"] or 0.0, grade["max_points"])
    return found


def answers(model: str, harness: str, run: str) -> list[dict]:
    return [json.loads(path.read_text()) for path in
            V3.glob(f"*/answers/{MODELS[model]}{SUFFIX[harness]}/{run}/*.json")
            if not path.parts[-5].startswith("physik-bauing")]


def exam_name(exam: str) -> str:
    course, session = exam.rsplit("_", 2)[0], exam.split("_", 1)[1]
    meta = json.loads(next((ROOT / "problemdb/data").glob(f"{course}/{session}/exam.json")).read_text())
    year, term = session.split("_") if "_" in session else (session, "")
    return f"{meta['course']} · {term.upper()} {year}".strip() if term else f"{meta['course']} · {session}"


def mechanics() -> list[dict]:
    """Per model, harness and run: how the answers ended."""
    rows = []
    for name in MODELS:
        for harness in HARNESSES:
            for run in RUNS:
                found = answers(name, harness, run)
                if not found:
                    continue
                written = [a for a in found if a["answer"].strip()]
                rows.append({
                    "model": name, "harness": harness, "run": run, "answers": len(found),
                    "empty": len(found) - len(written),
                    "cut off": sum(a.get("finish_reason") == "time" for a in found),
                    "by proposer": sum(a.get("submitted_by") == "proposer" for a in found) if harness == "correct"
                    else "",
                    "median seconds": round(statistics.median(a["seconds"] for a in found)),
                    "median characters": round(statistics.median(len(a["answer"]) for a in written)) if written else 0,
                })
    return rows


def main() -> None:
    grades = {(name, harness, run): points(name, harness, run)
              for name in MODELS for harness in HARNESSES for run in RUNS}
    common = set.intersection(*(set(found) for found in grades.values()))
    parts = sorted(part for part in common if not part[0].startswith("physik-bauing"))
    total = len({part for found in grades.values() for part in found})
    maximum = {part: grades[(next(iter(MODELS)), "concise", "run1")][part][1] for part in parts}
    problem = {part: (part[0], part[1].split(".")[0]) for part in parts}
    problems = sorted(set(problem.values()))
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, len(problems), size=(DRAWS, len(problems)))
    index = {p: i for i, p in enumerate(problems)}

    rows, diffs = [], {}
    top = np.array([maximum[part] for part in parts])
    for name in MODELS:
        share = {(h, r): np.array([grades[(name, h, r)][part][0] for part in parts]) for h in HARNESSES for r in RUNS}
        scores = {key: 100 * values.sum() / top.sum() for key, values in share.items()}
        gain = (share[("correct", "run1")] + share[("correct", "run2")]
                - share[("concise", "run1")] - share[("concise", "run2")]) / 2
        by_problem, top_problem = np.zeros(len(problems)), np.zeros(len(problems))
        for k, part in enumerate(parts):
            by_problem[index[problem[part]]] += gain[k]
            top_problem[index[problem[part]]] += top[k]
        boot = 100 * by_problem[draws].sum(axis=1) / top_problem[draws].sum(axis=1)
        low, high = np.percentile(boot, [2.5, 97.5])
        diffs[name] = (100 * gain.sum() / top.sum(), low, high)
        # parts where the mean over the two runs went up or down by at least half the part's points
        moved_up = int(((gain / top) >= 0.5).sum())
        moved_down = int(((gain / top) <= -0.5).sum())
        rows.append({"model": name, "parts": len(parts), "max points": top.sum(),
                     **{f"{h} {r}": round(s, 1) for (h, r), s in scores.items()},
                     "correct - concise": round(diffs[name][0], 1), "low": round(low, 1), "high": round(high, 1),
                     "parts up by half": moved_up, "parts down by half": moved_down})

    by_exam = defaultdict(dict)
    exams = sorted({part[0] for part in parts})
    for name in MODELS:
        for exam in exams:
            mine = [part for part in parts if part[0] == exam]
            exam_top = sum(maximum[part] for part in mine)
            mean = {h: sum(grades[(name, h, r)][part][0] for part in mine for r in RUNS) / 2 for h in HARNESSES}
            by_exam[exam][name] = 100 * (mean["correct"] - mean["concise"]) / exam_top
            rows.append({"model": name, "exam": exam, "parts": len(mine), "max points": exam_top,
                         "concise": round(100 * mean["concise"] / exam_top, 1),
                         "correct": round(100 * mean["correct"] / exam_top, 1),
                         "correct - concise": round(by_exam[exam][name], 1)})

    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "correct_vs_concise.csv", rows)
    how = mechanics()
    write(OUT / "correct_answers.csv", how)

    style()
    runs_chart(rows[:len(MODELS)], diffs, len(parts), top.sum())
    exams_chart(by_exam, exams, {exam: sum(1 for part in parts if part[0] == exam) for exam in exams})
    print(f"{len(parts)} of {total} parts graded in all 16 runs -> {OUT}")
    for row in rows[:len(MODELS)]:
        print(f"  {row['model']:25} concise {row['concise run1']:5} {row['concise run2']:5}   correct "
              f"{row['correct run1']:5} {row['correct run2']:5}   difference {row['correct - concise']:+5} "
              f"[{row['low']:+.1f}, {row['high']:+.1f}]   parts up/down by half: {row['parts up by half']}/"
              f"{row['parts down by half']}")
    print()
    for row in how:
        print("  " + "  ".join(f"{k} {v}" for k, v in row.items() if v != ""))


def write(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def runs_chart(rows: list[dict], diffs: dict, count: int, top: float) -> None:
    fig, ax = plt.subplots(figsize=(12.5, 0.62 * len(rows) + 3.3))
    for y, row in enumerate(rows):
        for harness, color, filled in (("concise", MUTED, False), ("correct", BLUE, True)):
            values = [row[f"{harness} {r}"] for r in RUNS]
            offset = -0.13 if harness == "concise" else 0.13
            ax.plot(values, [y + offset] * 2, color=color, linewidth=2, solid_capstyle="round", zorder=2)
            ax.scatter(values, [y + offset] * 2, s=70, zorder=3, linewidth=1.8,
                       facecolor=color if filled else SURFACE, edgecolor=color if not filled else SURFACE)
        gain, low, high = diffs[row["model"]]
        ax.text(101, y, f"{gain:+.1f}  [{low:+.1f}, {high:+.1f}]", va="center", fontsize=NUMBER, color=SECONDARY)
    ax.text(101, -0.75, "correct − concise [95% interval]", va="center", fontsize=SMALL, color=SECONDARY)
    ax.set_yticks(range(len(rows)), [row["model"] for row in rows])
    ax.set_ylim(len(rows) - 0.5, -1.0)
    ax.set_xlim(0, 100)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel("score, % of the maximum points")
    ax.xaxis.grid(True, color=GRID, linewidth=1)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    handles = [plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=MUTED, markerfacecolor=SURFACE,
                          markeredgecolor=MUTED, markeredgewidth=1.8, linewidth=2),
               plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=BLUE, linewidth=2)]
    fig.legend(handles, ["concise, one request: run 1 and run 2",
                         ("correct + concise, proposer and corrector: run 1 and run 2")], ncol=2, frameon=False, fontsize=LABEL, loc="upper left",
               bbox_to_anchor=(0.005, 1 - 1.35 / fig.get_figheight()))
    frame(fig, "Score with the correct strategy and with one request, both concise",
          f"The same {count} questions ({top:.0f} points) for every model and run. Each dot is one run; the line joins a "
          "model's two runs.\nThe interval of the difference shows which problems happen to be in the benchmark, not "
          "the variation between runs.", FOOTER, top=2.0, bottom=0.95, left=0.2, right=0.78)
    fig.savefig(OUT / "correct_vs_concise.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def exams_chart(by_exam: dict, exams: list[str], counts: dict) -> None:
    names = list(MODELS)
    values = np.array([[by_exam[exam][name] for name in names] for exam in exams])
    order = np.argsort(-values.mean(axis=1))
    values = values[order]
    labels = [f"{exam_name(exams[k])} · {counts[exams[k]]} parts" for k in order]
    bound = max(30.0, float(np.ceil(np.abs(values).max() / 10) * 10))
    cmap = LinearSegmentedColormap.from_list("diverging", DIVERGING)
    fig, ax = plt.subplots(figsize=(12.5, 0.52 * len(exams) + 3.6))
    ax.imshow(values, cmap=cmap, vmin=-bound, vmax=bound, aspect="auto")
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            fill = cmap((values[i, j] + bound) / (2 * bound))
            ax.text(j, i, f"{values[i, j]:+.0f}", ha="center", va="center", fontsize=NUMBER, color=ink_for(fill))
    ax.xaxis.tick_top()
    ax.set_xticks(range(len(names)), [m.replace(" ", "\n", 1) for m in names], fontsize=LABEL)
    ax.set_yticks(range(len(labels)), labels)
    ax.tick_params(length=0)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(names)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(labels)), minor=True)
    ax.grid(which="minor", color=SURFACE, linewidth=2.5)
    ax.tick_params(which="minor", length=0)
    frame(fig, "Change in score per exam with the correct strategy, correct − concise",
          "Mean of correct's two runs minus the mean of concise's, in % of the exam's maximum points. Blue: higher "
          "with correct; red: lower.\nRows sorted by the mean change over the models. One exam's change rests on few "
          "problems, so single cells move a lot from run to run.", FOOTER, top=2.35, bottom=0.6, left=0.33, right=0.99)
    fig.savefig(OUT / "correct_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
