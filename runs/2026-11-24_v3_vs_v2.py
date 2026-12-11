"""The concise-prompt experiment (v3) against baseline v2 (a single request), part by part: the same four models on the same
parts, two runs each, every answer graded by DeepSeek V4.1 Flash shown the figures (V4.1 Flash in v2, its 1017
version in v3).

    uv run python runs/2026-11-24_v3_vs_v2.py

Only the parts graded in all four runs of every model count, so that each model is compared on the same parts in both
baselines. The difference of a model is its mean over v3's two runs minus its mean over v2's, in points of 100; its
95% interval comes from a paired bootstrap over the problems, as in analysis.py, and shows how much the difference
depends on which problems are in the benchmark, not the variation between runs, which the two runs of each baseline
show instead. DeepSeek is not quite the same model in the two baselines: v2 ran V4.1 Flash, v3 its 1017 version.

Writes into the v3 report's analysis folder: concise_vs_v2.png (the score of each run), concise_by_exam.png (the
difference per exam) and concise_vs_v2.csv (the numbers behind them).
"""
import csv
import json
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

V2 = ROOT / "results/v2"
V3 = ROOT / "results/v3"
OUT = V3 / "_reports/10-exams~bare+concise/analysis/RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images"
GRADER = {"v2": "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-images",
          "v3": "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images"}
# name in the charts: (folder of the answers in v2, in v3)
MODELS = {"DeepSeek V4.1 Flash": ("RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-images",
                                  "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017~bare+concise-images"),
          "Qwen 3.6 35B": ("RCP-AIaaS_Qwen_Qwen3.6-35B-A3B-images", "RCP-AIaaS_Qwen_Qwen3.6-35B-A3B~bare+concise-images"),
          "Gemma 4 31B": ("CSCS-Inference_google_gemma-4-31B-it-images",
                          "CSCS-Inference_google_gemma-4-31B-it~bare+concise-images"),
          "Apertus v1.5 70B": ("CSCS-Inference_swiss-ai_Apertus-v1.5-70B-images",
                               "CSCS-Inference_swiss-ai_Apertus-v1.5-70B~bare+concise-images")}
RUNS = ("run1", "run2")
DRAWS, SEED = 2000, 0
# the diverging pair of the dataviz guide: red for a loss, blue for a gain, the neutral grey between them
DIVERGING = ["#b83434", "#e34948", "#f0efec", "#5598e7", "#256abf"]
FOOTER = ("2 runs each · same parts in both · graded by DeepSeek V4.1 Flash with the figures (v2) and its 1017 version "
          "(v3) · problems are unreviewed drafts")


def points(baseline: str, folder: str, run: str) -> dict[tuple[str, str], tuple[float, float]]:
    """(exam, item): (points, maximum) of one model's run, from the grade files."""
    found = {}
    for path in (V2 if baseline == "v2" else V3).glob(f"*/grades/{GRADER[baseline]}/{folder}/{run}/*.json"):
        grade = json.loads(path.read_text())
        found[(grade["exam_id"], grade["item_id"])] = (grade["points"] or 0.0, grade["max_points"])
    return found


def exam_name(exam: str) -> str:
    course, session = exam.rsplit("_", 2)[0], exam.split("_", 1)[1]
    meta = json.loads(next((ROOT / "problemdb/data").glob(f"{course}/{session}/exam.json")).read_text())
    year, term = session.split("_") if "_" in session else (session, "")
    return f"{meta['course']} · {term.upper()} {year}".strip() if term else f"{meta['course']} · {session}"


def main() -> None:
    grades = {(name, baseline, run): points(baseline, folders[baseline == "v3"], run)
              for name, folders in MODELS.items() for baseline in ("v2", "v3") for run in RUNS}
    common = set.intersection(*(set(found) for found in grades.values()))
    common = {part for part in common if not part[0].startswith("physik-bauing")}
    parts = sorted(common)
    maximum = {part: grades[(next(iter(MODELS)), "v3", "run1")][part][1] for part in parts}
    problem = {part: (part[0], part[1].split(".")[0]) for part in parts}
    problems = sorted(set(problem.values()))
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, len(problems), size=(DRAWS, len(problems)))
    index = {p: i for i, p in enumerate(problems)}

    rows, diffs = [], {}
    for name in MODELS:
        share = {key: np.array([grades[(name, *key)][part][0] for part in parts]) for key in
                 [(b, r) for b in ("v2", "v3") for r in RUNS]}
        top = np.array([maximum[part] for part in parts])
        scores = {key: 100 * values.sum() / top.sum() for key, values in share.items()}
        gain = (share[("v3", "run1")] + share[("v3", "run2")] - share[("v2", "run1")] - share[("v2", "run2")]) / 2
        # paired bootstrap over the problems: each draw takes problems with replacement, with all their parts
        by_problem = np.zeros(len(problems))
        top_problem = np.zeros(len(problems))
        for k, part in enumerate(parts):
            by_problem[index[problem[part]]] += gain[k]
            top_problem[index[problem[part]]] += top[k]
        boot = 100 * by_problem[draws].sum(axis=1) / top_problem[draws].sum(axis=1)
        low, high = np.percentile(boot, [2.5, 97.5])
        diffs[name] = (100 * gain.sum() / top.sum(), low, high)
        rows.append({"model": name, "parts": len(parts), "max points": top.sum(),
                     **{f"{b} {r}": round(s, 1) for (b, r), s in scores.items()},
                     "v3 - v2": round(diffs[name][0], 1), "low": round(low, 1), "high": round(high, 1)})

    by_exam = defaultdict(dict)
    exams = sorted({part[0] for part in parts})
    for name in MODELS:
        for exam in exams:
            mine = [part for part in parts if part[0] == exam]
            top = sum(maximum[part] for part in mine)
            mean = {b: sum(grades[(name, b, r)][part][0] for part in mine for r in RUNS) / 2 for b in ("v2", "v3")}
            by_exam[exam][name] = 100 * (mean["v3"] - mean["v2"]) / top
            rows.append({"model": name, "exam": exam, "parts": len(mine), "max points": top,
                         "v2": round(100 * mean["v2"] / top, 1), "v3": round(100 * mean["v3"] / top, 1),
                         "v3 - v2": round(by_exam[exam][name], 1)})

    OUT.mkdir(parents=True, exist_ok=True)
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with (OUT / "concise_vs_v2.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    style()
    runs_chart(rows[:len(MODELS)], diffs, len(parts), sum(maximum.values()))
    exams_chart(by_exam, exams, {exam: sum(1 for part in parts if part[0] == exam) for exam in exams})
    print(f"{len(parts)} parts graded in all 16 runs -> {OUT}: concise_vs_v2.png, concise_by_exam.png, "
          "concise_vs_v2.csv")
    for row in rows[:len(MODELS)]:
        print(f"  {row['model']:18} v2 {row['v2 run1']:5} {row['v2 run2']:5}   v3 {row['v3 run1']:5} {row['v3 run2']:5}"
              f"   difference {row['v3 - v2']:+5} [{row['low']:+.1f}, {row['high']:+.1f}]")


def runs_chart(rows: list[dict], diffs: dict, count: int, top: float) -> None:
    fig, ax = plt.subplots(figsize=(12.5, 0.62 * len(rows) + 3.3))
    for y, row in enumerate(rows):
        for baseline, color, filled in (("v2", MUTED, False), ("v3", BLUE, True)):
            values = [row[f"{baseline} {r}"] for r in RUNS]
            offset = -0.13 if baseline == "v2" else 0.13
            ax.plot(values, [y + offset] * 2, color=color, linewidth=2, solid_capstyle="round", zorder=2)
            ax.scatter(values, [y + offset] * 2, s=70, zorder=3, linewidth=1.8,
                       facecolor=color if filled else SURFACE, edgecolor=color if not filled else SURFACE)
        gain, low, high = diffs[row["model"]]
        ax.text(101, y, f"{gain:+.1f}  [{low:+.1f}, {high:+.1f}]", va="center", fontsize=NUMBER, color=SECONDARY)
    ax.text(101, -0.75, "v3 − v2 [95% interval]", va="center", fontsize=SMALL, color=SECONDARY)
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
    fig.legend(handles, ["baseline v2: run 1 and run 2", "concise-prompt experiment (v3): run 1 and run 2"], ncol=2, frameon=False,
               fontsize=LABEL, loc="upper left", bbox_to_anchor=(0.005, 1 - 1.35 / fig.get_figheight()))
    frame(fig, f"Concise-prompt experiment (v3) vs. baseline v2 on {count} shared questions",
          f"The same {count} questions ({top:.0f} points) for every model and run. Each dot is one run; the line joins a "
          "model's two runs.\nThe interval of the difference shows which problems happen to be in the benchmark, not "
          "the variation between runs.", FOOTER, top=2.0, bottom=0.95, left=0.16, right=0.8)
    fig.savefig(OUT / "concise_vs_v2.png", dpi=200, bbox_inches="tight")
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
    frame(fig, "Change in score per exam, concise-prompt experiment (v3) − baseline v2",
          "Mean of v3's two runs minus the mean of v2's, in % of the exam's maximum points. Blue: higher in v3; "
          "red: lower.\nRows sorted by the mean change over the models. One exam's change rests on few problems, so "
          "single cells move a lot from run to run.", FOOTER, top=2.35, bottom=0.6, left=0.33, right=0.99)
    fig.savefig(OUT / "concise_by_exam.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()
