"""The correct strategy (a proposer, then a corrector) against one request, both with the continuation, part by part:
the four models of v3 on the 241 parts of the ten civil engineering exams, three runs each, both arms answered in the
same night, every answer graded by DeepSeek V4.1 Flash 1017 shown the figures.

    uv run python runs/2026-12-09_correct_continue.py

Only the parts graded in all six runs of every model count, so that each model is compared on the same parts with both
harnesses. The difference of a model is its mean over correct's three runs minus its mean over bare's, in points of
100; its 95% interval comes from a paired bootstrap over the problems, as in analysis.py, and shows how much the
difference depends on which problems are in the benchmark, not the variation between runs, which the runs show.

The proposer of correct gets the same messages as a bare answer, so bare's answers stand in for the proposals, which
are not graded: the difference is what the corrector adds, plus the variation between runs. Both arms ran at the same
time, so the server's speed is the same for both.

Writes into the correct report's analysis folder: correct_vs_bare.png (the score of each run), correct_by_exam.png
(the difference per exam), correct_vs_bare.csv (the numbers behind them) and correct_answers.csv (per model, harness
and run: empty, cut-off, continued and repeating answers, who handed the answer in, time and length).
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
from common import strip_thinking
from harnesses.agent import repetition_start

RESULTS = ROOT / "results/correct-continue"
GRADER = "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images"
OUT = RESULTS / f"_reports/10-exams~correct+continue/analysis/{GRADER}"
HARNESSES = ("bare", "correct")
SUFFIX = {"bare": "~bare+continue-images", "correct": "~correct+continue-images"}
MODELS = {"DeepSeek V4.1 Flash 1017": "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017",
          "Qwen 3.6 35B": "RCP-AIaaS_Qwen_Qwen3.6-35B-A3B",
          "Gemma 4 31B": "CSCS-Inference_google_gemma-4-31B-it",
          "Apertus v1.5 70B": "CSCS-Inference_swiss-ai_Apertus-v1.5-70B"}
RUNS = ("run1", "run2", "run3")
DRAWS, SEED = 2000, 0
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]
FOOTER = ("3 runs each, both arms in the same night · same parts for both harnesses · graded by DeepSeek V4.1 Flash "
          "1017 with the figures · problems are unreviewed drafts")


def points(model: str, harness: str, run: str) -> dict[tuple[str, str], tuple[float, float]]:
    """(exam, item): (points, maximum) of one model's run, from the grade files."""
    found = {}
    for path in RESULTS.glob(f"*/grades/{GRADER}/{MODELS[model]}{SUFFIX[harness]}/{run}/*.json"):
        grade = json.loads(path.read_text())
        found[(grade["exam_id"], grade["item_id"])] = (grade["points"] or 0.0, grade["max_points"])
    return found


def answers(model: str, harness: str, run: str) -> list[dict]:
    return [json.loads(path.read_text()) for path in
            RESULTS.glob(f"*/answers/{MODELS[model]}{SUFFIX[harness]}/{run}/*.json")]


def exam_name(exam: str) -> str:
    course, session = exam.rsplit("_", 2)[0], exam.split("_", 1)[1]
    meta = json.loads(next((ROOT / "problemdb/data").glob(f"{course}/{session}/exam.json")).read_text())
    year, term = session.split("_") if "_" in session else (session, "")
    return f"{meta['course']} · {term.upper()} {year}".strip() if term else f"{meta['course']} · {session}"


def repeats(text: str) -> bool:
    return repetition_start(strip_thinking(text or "")) is not None


def last(answer: dict, agent: str) -> dict | None:
    requests = [request for request in answer.get("trace", []) if request["agent"] == agent]
    return requests[-1] if requests else None


def mechanics() -> list[dict]:
    """Per model, harness and run: how the answers ended. For correct, also how the proposals ended (the proposal is
    the proposer's last reply) and how often the corrector was cut off or repeated itself."""
    rows = []
    for name in MODELS:
        for harness in HARNESSES:
            for run in RUNS:
                found = answers(name, harness, run)
                if not found:
                    continue
                written = [a for a in found if strip_thinking(a["answer"]).strip()]
                row = {
                    "model": name, "harness": harness, "run": run, "answers": len(found),
                    "empty": len(found) - len(written),
                    "cut off": sum(a.get("finish_reason") == "time" for a in found),
                    "continued": sum(any(n["requests"] > 1 for n in a.get("agents", {}).values()) for a in found),
                    "repeating": sum(repeats(a["answer"]) for a in found),
                    "median seconds": round(statistics.median(a["seconds"] for a in found)),
                    "median characters": round(statistics.median(len(a["answer"]) for a in written)) if written else 0,
                }
                if harness == "correct":
                    proposals = [last(a, "proposer") for a in found]
                    correctors = [last(a, "corrector") for a in found]
                    row.update({
                        "proposal empty": sum(not p or not strip_thinking(p.get("reply") or "").strip()
                                              for p in proposals),
                        "proposal cut off": sum(bool(p) and p["finish_reason"] == "time" for p in proposals),
                        "proposal repeating": sum(bool(p) and repeats(p.get("reply")) for p in proposals),
                        "corrector cut off": sum(bool(c) and c["finish_reason"] == "time" for c in correctors),
                        "corrector repeating": sum(bool(c) and repeats(c.get("reply")) for c in correctors),
                        "by proposer": sum(a.get("submitted_by") == "proposer" for a in found),
                    })
                rows.append(row)
    return rows


def main() -> None:
    grades = {(name, harness, run): points(name, harness, run)
              for name in MODELS for harness in HARNESSES for run in RUNS}
    common = set.intersection(*(set(found) for found in grades.values()))
    parts = sorted(common)
    total = len({part for found in grades.values() for part in found})
    maximum = {part: grades[(next(iter(MODELS)), "bare", "run1")][part][1] for part in parts}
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
        gain = sum(share[("correct", r)] - share[("bare", r)] for r in RUNS) / len(RUNS)
        by_problem, top_problem = np.zeros(len(problems)), np.zeros(len(problems))
        for k, part in enumerate(parts):
            by_problem[index[problem[part]]] += gain[k]
            top_problem[index[problem[part]]] += top[k]
        boot = 100 * by_problem[draws].sum(axis=1) / top_problem[draws].sum(axis=1)
        low, high = np.percentile(boot, [2.5, 97.5])
        diffs[name] = (100 * gain.sum() / top.sum(), low, high)
        # parts where the mean over the runs went up or down by at least half the part's points
        rows.append({"model": name, "parts": len(parts), "max points": top.sum(),
                     **{f"{h} {r}": round(s, 1) for (h, r), s in scores.items()},
                     "bare mean": round(sum(scores[("bare", r)] for r in RUNS) / len(RUNS), 1),
                     "correct mean": round(sum(scores[("correct", r)] for r in RUNS) / len(RUNS), 1),
                     **{f"correct - bare {r}": round(scores[("correct", r)] - scores[("bare", r)], 1) for r in RUNS},
                     "correct - bare": round(diffs[name][0], 1), "low": round(low, 1), "high": round(high, 1),
                     "parts up by half": int(((gain / top) >= 0.5).sum()),
                     "parts down by half": int(((gain / top) <= -0.5).sum())})

    by_exam = defaultdict(dict)
    exams = sorted({part[0] for part in parts})
    for name in MODELS:
        for exam in exams:
            mine = [part for part in parts if part[0] == exam]
            exam_top = sum(maximum[part] for part in mine)
            mean = {h: sum(grades[(name, h, r)][part][0] for part in mine for r in RUNS) / len(RUNS)
                    for h in HARNESSES}
            by_exam[exam][name] = 100 * (mean["correct"] - mean["bare"]) / exam_top
            rows.append({"model": name, "exam": exam, "parts": len(mine), "max points": exam_top,
                         "bare": round(100 * mean["bare"] / exam_top, 1),
                         "correct": round(100 * mean["correct"] / exam_top, 1),
                         "correct - bare": round(by_exam[exam][name], 1)})

    OUT.mkdir(parents=True, exist_ok=True)
    write(OUT / "correct_vs_bare.csv", rows)
    how = mechanics()
    write(OUT / "correct_answers.csv", how)

    style()
    runs_chart(rows[:len(MODELS)], diffs, len(parts), top.sum())
    exams_chart(by_exam, exams, {exam: sum(1 for part in parts if part[0] == exam) for exam in exams})
    print(f"{len(parts)} of {total} parts graded in all {len(MODELS) * len(HARNESSES) * len(RUNS)} runs -> {OUT}")
    for row in rows[:len(MODELS)]:
        print(f"  {row['model']:25} bare " + " ".join(f"{row[f'bare {r}']:5}" for r in RUNS)
              + "   correct " + " ".join(f"{row[f'correct {r}']:5}" for r in RUNS)
              + f"   difference {row['correct - bare']:+5} [{row['low']:+.1f}, {row['high']:+.1f}]"
              f"   parts up/down by half: {row['parts up by half']}/{row['parts down by half']}")
    print()
    for row in how:
        print("  " + "  ".join(f"{k} {v}" for k, v in row.items()))


def write(path: Path, rows: list[dict]) -> None:
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def runs_chart(rows: list[dict], diffs: dict, count: int, top: float) -> None:
    fig, ax = plt.subplots(figsize=(12.5, 0.62 * len(rows) + 3.3))
    for y, row in enumerate(rows):
        for harness, color, filled in (("bare", MUTED, False), ("correct", BLUE, True)):
            values = [row[f"{harness} {r}"] for r in RUNS]
            offset = -0.13 if harness == "bare" else 0.13
            ax.plot([min(values), max(values)], [y + offset] * 2, color=color, linewidth=2, solid_capstyle="round",
                    zorder=2)
            ax.scatter(values, [y + offset] * len(values), s=70, zorder=3, linewidth=1.8,
                       facecolor=color if filled else SURFACE, edgecolor=color if not filled else SURFACE)
        gain, low, high = diffs[row["model"]]
        ax.text(101, y, f"{gain:+.1f}  [{low:+.1f}, {high:+.1f}]", va="center", fontsize=NUMBER, color=SECONDARY)
    ax.text(101, -0.75, "correct − bare [95% interval]", va="center", fontsize=SMALL, color=SECONDARY)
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
    fig.legend(handles, ["bare + continue, one request: runs 1 to 3",
                         "correct + continue, proposer and corrector: runs 1 to 3"], ncol=2, frameon=False,
               fontsize=LABEL, loc="upper left", bbox_to_anchor=(0.005, 1 - 1.35 / fig.get_figheight()))
    frame(fig, "Score with the correct strategy and with one request, both with the continuation",
          f"The same {count} questions ({top:.0f} points) for every model and run. Each dot is one run; the line spans a "
          "model's three runs.\nThe interval of the difference shows which problems happen to be in the benchmark, not "
          "the variation between runs.", FOOTER, top=2.0, bottom=0.95, left=0.2, right=0.78)
    fig.savefig(OUT / "correct_vs_bare.png", dpi=200, bbox_inches="tight")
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
    frame(fig, "Change in score per exam with the correct strategy, correct − bare, both with the continuation",
          "Mean of correct's three runs minus the mean of bare's, in % of the exam's maximum points. Blue: higher "
          "with correct; red: lower.\nRows sorted by the mean change over the models. One exam's change rests on few "
          "problems, so single cells move a lot from run to run.", FOOTER, top=2.35, bottom=0.6, left=0.33, right=0.99)
    fig.savefig(OUT / "correct_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
