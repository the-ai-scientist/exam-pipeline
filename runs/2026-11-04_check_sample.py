"""A check of the graders on 50 answers of run 1 of baseline v2, drawn on 4 November 2026. Each answer is graded from
the same text the graders were sent, before their points are looked at; the grades are then checked on a sheet.

    uv run python runs/2026-11-04_check_sample.py draw                 # the 50 answers -> results/v2/samples/check-50.csv
    uv run python runs/2026-11-04_check_sample.py show 7               # answer 7 as the graders saw it, without the model
    uv run python runs/2026-11-04_check_sample.py record 7 2 0 1 --note "..."  # points per step -> check-50/draft.json
    uv run python runs/2026-11-04_check_sample.py graders 7            # every grader's points on answer 7, per step
    uv run python runs/2026-11-04_check_sample.py compare              # every grader against the draft grades
    uv run python runs/2026-11-04_check_sample.py sheet                # the review sheet -> check-50/sheet.html
    uv run python runs/2026-11-04_check_sample.py compare --reference leo.json   # against Leo's checked grades
    uv run python runs/2026-11-04_check_sample.py --sample check-disputed draw-disputed   # the 25 most disputed
    uv run python runs/2026-11-04_check_sample.py --sample check-disputed show 3          # and so on, as above

The answers are drawn from the written answers of run 1 (an empty answer gets 0 from every grader without a request)
in six groups: the kind of part (no figures, figures in the question, figures in the solution) and whether the
complete graders gave it the same points (agreed) or not (split). Split answers are drawn more often than their share,
so each answer carries a weight, its group's size over the number drawn from it, for estimates over all answers. At
most one answer per part, so that the 50 answers come from 50 parts; this makes the weights slightly approximate.
"""
import argparse
import contextlib
import csv
import io
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import numpy as np

import exam_items
import exams
import images
import prompts
from analysis import DRAWS, short
from common import read_json, slug, write_csv, write_json

V = ROOT / "results" / "v2"
DATA = ROOT / "problemdb" / "data"
DISAGREEMENTS = V / "_reports" / "11-exams" / "graders" / "disagreements.csv"
SAMPLE = V / "samples" / "check-50.csv"  # the set in use, chosen with --sample
DRAFT = V / "samples" / "check-50" / "draft.json"
SEED = 4
SAMPLE_OF = 1872  # the written answers of run 1 the sample is drawn from
# the complete graders, whose spread ranks the disputed answers (GLM-5.3 and Nemotron graded only some answers)
COMPLETE = ["DeepSeek V4.1 Flash", "Kimi K2.7", "Qwen 3.6 35B", "gpt-oss-120b", "DeepSeek V4.1 Flash with figures",
            "Kimi K2.7 with figures", "Qwen 3.6 35B with figures"]
# the small groups first, so that the rule of one answer per part leaves them enough to choose from
DRAWN = {("solution figures", "split"): 8, ("solution figures", "agreed"): 8, ("no figures", "split"): 9,
         ("question figures", "split"): 9, ("no figures", "agreed"): 8, ("question figures", "agreed"): 8}


def draw() -> None:
    if SAMPLE.exists():
        sys.exit(f"{SAMPLE} exists: the sample is drawn once.")
    groups: dict[tuple[str, str], list[dict]] = {}
    for r in csv.DictReader(DISAGREEMENTS.open(encoding="utf-8")):
        agreement = "agreed" if float(r["panel spread, % of the part"]) == 0 else "split"
        groups.setdefault((r["parts"], agreement), []).append(r)
    rng = random.Random(SEED)
    used, sample = set(), []
    for key, count in DRAWN.items():
        pool = sorted(groups[key], key=lambda r: (r["exam_id"], r["item_id"], r["model"]))
        rng.shuffle(pool)
        chosen = []
        for r in pool:
            if len(chosen) < count and (r["exam_id"], r["item_id"]) not in used:
                used.add((r["exam_id"], r["item_id"]))
                chosen.append(r)
        sample += [{"exam_id": r["exam_id"], "item_id": r["item_id"], "model": r["model"], "run": r["run"],
                    "kind": key[0], "graders": key[1], "group size": len(groups[key]), "drawn": count,
                    "weight": len(groups[key]) / count, "answer": answer_path(r)} for r in chosen]
    rng.shuffle(sample)  # the order tells nothing about the group
    write_csv(SAMPLE, [{"n": n, **row} for n, row in enumerate(sample, 1)])
    print(f"{len(sample)} answers from {len(used)} parts -> {SAMPLE.relative_to(ROOT)}")
    for key, count in DRAWN.items():
        print(f"  {key[0]}, {key[1]}: {count} of {len(groups[key])}")


def draw_disputed(count: int) -> None:
    """The answers the complete graders disagree on most, by the standard deviation of their points (so that large
    parts, where the grader moves a score most, come first), at most one per part and none of the 50 drawn before.
    Not a random sample: each answer has weight 1 and the results describe only these answers."""
    if SAMPLE.exists():
        sys.exit(f"{SAMPLE} exists: the set is drawn once.")
    drawn = {(r["exam_id"], r["item_id"], r["model"])
             for r in csv.DictReader((V / "samples" / "check-50.csv").open(encoding="utf-8"))}
    ranked = []
    for r in csv.DictReader(DISAGREEMENTS.open(encoding="utf-8")):
        points = [float(r[g]) for g in COMPLETE if r[g] != ""]
        if len(points) >= 3 and (r["exam_id"], r["item_id"], r["model"]) not in drawn:
            ranked.append((float(np.std(points)), r))
    ranked.sort(key=lambda x: (-x[0], x[1]["exam_id"], x[1]["item_id"], x[1]["model"]))
    used, chosen = set(), []
    for spread, r in ranked:
        if len(chosen) < count and (r["exam_id"], r["item_id"]) not in used:
            used.add((r["exam_id"], r["item_id"]))
            chosen.append({"exam_id": r["exam_id"], "item_id": r["item_id"], "model": r["model"], "run": r["run"],
                           "kind": r["parts"], "graders": f"SD {spread:.2f} points of {r['max points']}",
                           "group size": 1, "drawn": 1, "weight": 1.0, "answer": answer_path(r)})
    random.Random(SEED).shuffle(chosen)  # the order tells nothing about the rank
    write_csv(SAMPLE, [{"n": n, **row} for n, row in enumerate(chosen, 1)])
    print(f"{len(chosen)} answers from {len(used)} parts -> {SAMPLE.relative_to(ROOT)}")


def answer_path(r: dict) -> str:
    for path in sorted((V / r["exam_id"] / "answers").glob(f"*/run{r['run']}/{slug(r['item_id'])}.json")):
        if short(read_json(path)["model"]) == r["model"]:
            return str(path.relative_to(ROOT))
    sys.exit(f"No answer of {r['model']} to {r['exam_id']} {r['item_id']}")


def row(n: int) -> dict:
    rows = list(csv.DictReader(SAMPLE.open(encoding="utf-8")))
    return rows[n - 1]


def item_of(r: dict) -> dict:
    with contextlib.redirect_stdout(io.StringIO()):
        items = exams.load_items([DATA], True)
    return next(i for i in items if (i["exam_id"], i["item_id"]) == (r["exam_id"], r["item_id"]))


def compact(text: str) -> str:
    """A degenerate answer made shorter to read: a block of up to four lines repeated three times or more is kept
    once with its count, and a line over 2,000 characters (a phrase repeated without end) is cut in the middle, both
    marked. Ordinary answers come out unchanged."""
    lines = [line if len(line) <= 2000 else f"{line[:500]} [... {len(line) - 800:,} characters left out ...] "
             f"{line[-300:]}" for line in text.split("\n")]
    out, k = [], 0
    while k < len(lines):
        for size in (1, 2, 3, 4):
            block, times = lines[k:k + size], 1
            while len(block) == size and lines[k + times * size:k + (times + 1) * size] == block:
                times += 1
            if times >= 3 and any(line.strip() for line in block):
                out += block + [f"[the {size} line(s) above {times - 1} more times]"]
                k += size * times
                break
        else:
            out.append(lines[k])
            k += 1
    return "\n".join(out)


def show(n: int) -> None:
    r = row(n)
    item = item_of(r)
    answer = compact(read_json(ROOT / r["answer"])["answer"])
    question, solution = item["question"]["figures"], item["grading"]["solution_figures"]
    print(f"=== Answer {n}: {r['exam_id']} {r['item_id']}, {r['kind']}\n")
    print(prompts.figures_note(len(question), len(solution)) + prompts.grade_user(item, answer))
    for what, files in (("question", question), ("solution", solution)):
        for file in files:
            print(f"{what} figure: {Path(item['exam_dir']) / file}")


def record(n: int, points: list[float], note: str) -> None:
    r = row(n)
    rubric = item_of(r)["grading"]["rubric"]
    if len(points) != len(rubric):
        sys.exit(f"The part has {len(rubric)} steps, not {len(points)}.")
    for k, (p, criterion) in enumerate(zip(points, rubric), 1):
        if not any(abs(p - score) <= 1e-9 for score in criterion["allowed"]):
            sys.exit(f"Step {k}: {p:g} is not one of the allowed scores {exam_items.scores_text(criterion['allowed'])}.")
    checked = read_json(DRAFT) if DRAFT.exists() else {}
    checked[str(n)] = {"exam_id": r["exam_id"], "item_id": r["item_id"], "steps": points, "points": sum(points),
                       "max_points": sum(c["points"] for c in rubric), "note": note}
    DRAFT.parent.mkdir(parents=True, exist_ok=True)
    write_json(DRAFT, dict(sorted(checked.items(), key=lambda kv: int(kv[0]))))
    total = sum(1 for _ in csv.DictReader(SAMPLE.open(encoding="utf-8")))
    print(f"answer {n}: {sum(points):g} points ({' '.join(f'{p:g}' for p in points)}), {len(checked)} of {total} "
          "recorded")


def graders(n: int) -> None:
    r = row(n)
    solver = Path(r["answer"]).parts[-3]  # results/v2/<exam>/answers/<solver>/run1/<item>.json
    exam = V / r["exam_id"]
    for path in sorted((exam / "grades").glob(f"*/{solver}/run{r['run']}/{slug(r['item_id'])}.json")):
        grade = read_json(path)
        name = short(grade["grader_model"]) + (" with figures" if grade["grader_images"] else "")
        steps = " ".join(f"{s['awarded']:g}" for s in grade["grade"]["steps"])
        print(f"  {name:34} {grade['points']:>5g}/{grade['max_points']:g}   steps {steps}")
    mine = (read_json(DRAFT) if DRAFT.exists() else {}).get(str(n))
    if mine:
        print(f"  {'draft':34} {mine['points']:>5g}/{mine['max_points']:g}   steps "
              + " ".join(f"{p:g}" for p in mine["steps"]))
    print(f"  ({r['model']}; {r['kind']}, graders {r['graders']})")


def compare(reference: str) -> None:
    """Each grader against the reference grades of the sample (the draft grades, or the checked ones): the mean absolute
    and signed difference in % of the part, weighted to all written answers of run 1, with a 95% interval from
    resampling the answers, and the share of answers with the same points. The median of the graders that graded an
    answer is compared too, as a candidate panel grade."""
    ref = read_json(DRAFT.parent / reference)
    found: dict[str, list[tuple[float, float, bool]]] = {}  # grader: [(difference in % of the part, weight, same)]
    for r in csv.DictReader(SAMPLE.open(encoding="utf-8")):
        mine = ref.get(r["n"])
        if not mine:
            continue
        solver = Path(r["answer"]).parts[-3]
        points = {}
        for path in (V / r["exam_id"] / "grades").glob(f"*/{solver}/run{r['run']}/{slug(r['item_id'])}.json"):
            grade = read_json(path)
            points[short(grade["grader_model"]) + (" with figures" if grade["grader_images"] else "")] = grade["points"]
        points["median of the graders"] = float(np.median(list(points.values())))
        for name, p in points.items():
            found.setdefault(name, []).append((100 * (p - mine["points"]) / mine["max_points"], float(r["weight"]),
                                               abs(p - mine["points"]) < 1e-9))
    rng = np.random.default_rng(SEED)
    rows = []
    for name, values in sorted(found.items(), key=lambda kv: np.average([abs(d) for d, _, _ in kv[1]],
                                                                         weights=[w for _, w, _ in kv[1]])):
        d, w, same = (np.array(column) for column in zip(*values))
        draws = rng.integers(0, len(d), size=(DRAWS, len(d)))
        spread = (np.abs(d)[draws] * w[draws]).sum(1) / w[draws].sum(1)
        low, high = np.percentile(spread, [2.5, 97.5])
        signed_low, signed_high = np.percentile((d[draws] * w[draws]).sum(1) / w[draws].sum(1), [2.5, 97.5])
        rows.append({"grader": name, "answers": len(d),
                     "mean absolute difference, % of the part": round(float(np.average(np.abs(d), weights=w)), 1),
                     "low": round(float(low), 1), "high": round(float(high), 1),
                     "mean signed difference, % of the part": round(float(np.average(d, weights=w)), 1),
                     "signed low": round(float(signed_low), 1), "signed high": round(float(signed_high), 1),
                     "same points, %": round(100 * float(np.average(same, weights=w)), 0),
                     "unweighted mean absolute difference": round(float(np.abs(d).mean()), 1)})
    out = DRAFT.parent / f"vs_{Path(reference).stem}.csv"
    write_csv(out, rows)
    scope = (f"weighted to the {SAMPLE_OF:,} written answers of run 1" if SAMPLE.stem == "check-50"
             else f"on these {max(r['answers'] for r in rows)} answers only, unweighted")
    print(f"Against {reference}, {scope} (difference = grader minus reference, % of the part):")
    for r in rows:
        print(f"  {r['grader']:34} {r['answers']:>3} answers  |diff| {r['mean absolute difference, % of the part']:>5}"
              f" ({r['low']}-{r['high']})  signed {r['mean signed difference, % of the part']:>+6}  "
              f"same {r['same points, %']:>4.0f}%")
    print(f"-> {out.relative_to(ROOT)}")


def charts(reference: str) -> None:
    """Two charts from the comparisons of both sets against the same reference: each grader's mean absolute
    difference (accuracy.png) and mean signed difference (bias.png), the drawn sample left and the disputed set right,
    in results/v2/samples/."""
    from graders import BLUE, MUTED, SCORE, SOME, dot, reach, rows_axis, save
    from analysis import NUMBER, SECONDARY, SURFACE, style
    import matplotlib.pyplot as plt

    style()
    stem = Path(reference).stem
    sets = []
    for name, title in (("check-50", "Drawn at random"), ("check-disputed", "Most disputed")):
        path = V / "samples" / name / f"vs_{stem}.csv"
        if path.exists():
            sets.append((title, {r["grader"]: r for r in csv.DictReader(path.open(encoding="utf-8"))}))
    if not sets:
        sys.exit(f"No comparison against {reference} yet: run compare first.")
    first = sets[0][1]
    partial = {"GLM-5.3", "Nemotron 3 Super"}  # graded only a sample, or did not finish
    median = "median of the graders"
    found = {g for _, rows in sets for g in rows}
    complete = sorted(found - partial - {median},
                      key=lambda g: float(first[g]["mean absolute difference, % of the part"]) if g in first else 99)
    order = complete + [median] + sorted(found & partial)  # the partial graders below a line, as in consensus.png
    who = "grades checked by hand" if stem == "leo" else "draft grades, still being checked by hand"
    footer = (f"reference: {who} · written answers of run 1 of v2 · 95% intervals: resampling the answers "
              f"({DRAWS:,} draws)")
    out = V / "samples"
    for key, low_key, high_key, name in (
            ("mean absolute difference, % of the part", "low", "high", "accuracy.png"),
            ("mean signed difference, % of the part", "signed low", "signed high", "bias.png")):
        signed = name == "bias.png"
        values = [float(r[k]) for _, rows in sets for r in rows.values() for k in (low_key, high_key)]
        low, high = (-reach(values), reach(values)) if signed else (0, reach(values))
        room = 0 if signed else 0.15 * high  # for the count after an interval near the right edge
        fig, axes = plt.subplots(1, len(sets), figsize=(6.4 * len(sets) + 1.5, 0.5 * len(order) + 3.6),
                                 sharey=True, squeeze=False)
        for ax, (title, rows) in zip(axes[0], sets):
            rows_axis(ax, order, low, high + room, zero=signed)
            answers = max(int(r["answers"]) for r in rows.values())
            for y, grader in enumerate(order):
                r = rows.get(grader)
                if r is None:
                    ax.text(low + 0.5, y, "–", va="center", color=MUTED)
                    continue
                color = MUTED if grader == "median of the graders" else BLUE
                dot(ax, y, float(r[key]), float(r[low_key]), float(r[high_key]), color=color,
                    hollow=grader in partial)
                if int(r["answers"]) < answers:  # a text grader, or one that graded only some of the answers
                    # after the interval, or for a difference in a column on the right, clear of the line at 0
                    at = 0.7 * high if signed else float(r[high_key]) + 0.012 * (high - low)
                    ax.text(at, y, f"{r['answers']} of {answers}", va="center", fontsize=NUMBER, color=SECONDARY,
                            bbox={"facecolor": SURFACE, "edgecolor": "none", "pad": 1.5}, zorder=5)
            ax.axhline(len(complete) + 0.5, color=MUTED, linewidth=1)
            ax.set_title(f"{title} ({answers} answers)")
            ax.set_xlabel("← fewer   grader minus reference, % of a question's points   more →" if signed
                          else "mean difference from the reference, % of a question's points")
        fig.subplots_adjust(wspace=0.15)
        if signed:
            subtitle = ("How many points a grader gives on average compared with the reference, in % of a question's points: left"
                        " of 0 it is\nharsher, right of 0 more lenient. Left: answers drawn at random, weighted to the "
                        f"{SAMPLE_OF:,} written answers that every\ncomplete grader in the relevant panel graded. Right: the answers on which "
                        "the graders disagreed most, each counted once.\nA count on the right: how many of the 50 or 25 answers that grader "
                        "graded; no count means all of them.")
            title = "Whether each grader gives more or fewer points than the reference grades"
        else:
            subtitle = ("The mean absolute difference between a grader's points and the reference grade, in % of "
                        "a question's points (lower: closer). Left: answers\ndrawn at random, weighted to the "
                        f"{SAMPLE_OF:,} written answers of run 1 that every complete grader in the relevant panel graded. Right:\n"
                        "the answers on which the graders disagreed most (largest spread in points), each counted once. A count after an\n"
                        "interval says how many of the 50 or 25 answers that grader graded; no count means all of them. Text-only passes skip "
                        "the questions whose solution is a figure.")
            title = "Each grader's mean distance from the reference grades"
        legend = [(SCORE, "grader, with its 95% interval"), (SOME, "not a complete grader: a sample or unfinished"),
                  (plt.Line2D([], [], marker="o", linestyle="-", markersize=8, color=MUTED, linewidth=2),
                   "median of the graders' points, as one grader")]
        save(fig, title, subtitle, footer, legend, out, f"{name[:-4]}_vs_{stem}.png", 0.24)
        print(f"-> {(out / f'{name[:-4]}_vs_{stem}.png').relative_to(ROOT)}")


def sheet() -> None:
    """The review sheet: per answer the text the graders were sent (with the figures), the draft points per step with their
    reason, and the graders' points behind a toggle, without the model's name. Leo sets his points, ticks each answer
    as checked and exports leo.json, which `compare --reference leo.json` reads. A local file, kept in results/."""
    with contextlib.redirect_stdout(io.StringIO()):
        items = {(i["exam_id"], i["item_id"]): i for i in exams.load_items([DATA], True)}
    checked = read_json(DRAFT)
    answers = []
    for r in csv.DictReader(SAMPLE.open(encoding="utf-8")):
        item = items[(r["exam_id"], r["item_id"])]
        question, grading = item["question"], item["grading"]
        solver = Path(r["answer"]).parts[-3]
        graders = []
        for path in sorted((V / r["exam_id"] / "grades").glob(f"*/{solver}/run{r['run']}/{slug(r['item_id'])}.json")):
            grade = read_json(path)
            graders.append({"name": short(grade["grader_model"]) + (" with figures" if grade["grader_images"] else ""),
                            "points": grade["points"], "steps": [s["awarded"] for s in grade["grade"]["steps"]]})
        answers.append({
            "n": int(r["n"]), "exam_id": r["exam_id"], "item_id": r["item_id"], "kind": r["kind"],
            "instructions": question["instructions"], "context": question["context"], "prompt": question["prompt"],
            "points": question["points"], "solution": grading["solution"], "notes": grading["notes"],
            "rubric": [{"points": c["points"], "allowed": c["allowed"], "criterion": c["criterion"]}
                       for c in grading["rubric"]],
            "question_figures": [images.file_url(Path(item["exam_dir"]) / f) for f in question["figures"]],
            "solution_figures": [images.file_url(Path(item["exam_dir"]) / f) for f in grading["solution_figures"]],
            "answer": compact(read_json(ROOT / r["answer"])["answer"]), "draft": checked[r["n"]],
            "graders": graders})
    out = DRAFT.parent / "sheet.html"
    data = json.dumps(answers, ensure_ascii=False).replace("</", "<\\/")  # no '</script>' inside the data
    out.write_text(SHEET.replace("/*DATA*/", data).replace("check-50-leo", f"{SAMPLE.stem}-leo")
                   .replace("Grader check", f"Grader check ({SAMPLE.stem})"), encoding="utf-8")
    print(f"{len(answers)} answers -> {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB); open it in a browser")


SHEET = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Grader check</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/contrib/auto-render.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/marked/4.3.0/marked.min.js"></script>
<style>
  :root { --ink: #1f1f1d; --muted: #6b6a66; --line: #dddcd7; --surface: #fbfbf9; --card: #ffffff;
          --blue: #2a78d6; --soft: #eef4fc; --warn: #fdf1e7; }
  body { margin: 0; background: var(--surface); color: var(--ink); font: 16px/1.5 -apple-system, "Helvetica Neue",
         Arial, sans-serif; }
  header { position: sticky; top: 0; z-index: 2; background: var(--card); border-bottom: 1px solid var(--line);
           padding: 10px 16px; display: flex; gap: 16px; align-items: center; flex-wrap: wrap; }
  header h1 { font-size: 18px; margin: 0; }
  header button { font: inherit; padding: 6px 12px; border: 1px solid var(--blue); background: var(--blue);
                  color: #fff; border-radius: 6px; cursor: pointer; }
  nav { display: flex; flex-wrap: wrap; gap: 4px; }
  nav a { font-size: 13px; padding: 2px 6px; border: 1px solid var(--line); border-radius: 4px; color: var(--ink);
          text-decoration: none; }
  nav a.done { background: var(--soft); border-color: var(--blue); }
  main { max-width: 1000px; margin: 0 auto; padding: 16px; }
  .card { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 16px 20px;
          margin-bottom: 24px; }
  .card h2 { font-size: 20px; margin: 0 0 8px; }
  h3 { font-size: 15px; text-transform: uppercase; letter-spacing: .04em; color: var(--muted); margin: 18px 0 6px; }
  .answer { background: #f6f6f3; border-radius: 6px; padding: 8px 14px; max-height: 600px; overflow: auto; }
  img { max-width: 100%; border: 1px solid var(--line); margin: 6px 0; }
  table { border-collapse: collapse; width: 100%; font-size: 15px; }
  th, td { border-bottom: 1px solid var(--line); padding: 6px 8px; text-align: left; vertical-align: top; }
  td.num, th.num { text-align: right; white-space: nowrap; }
  select { font: inherit; }
  .changed { background: var(--warn); }
  .note { background: var(--soft); border-radius: 6px; padding: 8px 12px; }
  textarea { width: 100%; min-height: 50px; font: inherit; box-sizing: border-box; }
  details { margin: 8px 0; } summary { cursor: pointer; color: var(--blue); }
  .muted { color: var(--muted); font-size: 14px; }
  pre { white-space: pre-wrap; }
</style>
</head>
<body>
<header>
  <h1>Grader check</h1><span id="progress"></span>
  <button id="export">Export leo.json</button>
  <nav id="nav"></nav>
</header>
<main>
  <p class="muted">For each answer: read the question, the official solution and the answer, then set your points per
  step (they start at the draft grades) and tick "checked". Changed steps turn orange. Your work is kept in this browser; the
  export downloads leo.json for <code>compare --reference leo.json</code>. Very repetitive answers are shortened, with a
  marker where text is left out.</p>
  <div id="cards"></div>
</main>
<script id="data" type="application/json">/*DATA*/</script>
<script>
const DATA = JSON.parse(document.getElementById("data").textContent);
const KEY = "check-50-leo";
let state = {};
try { state = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) { state = {}; }
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} progress(); }
const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
function md(text) {  // markdown, with the formulas kept away from the markdown parser
  if (!text) return "";
  const math = [];
  text = text.replace(/\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]|\\\([\s\S]+?\\\)|\$[^$\n]+?\$/g,
                      m => { math.push(m); return "@@MATH" + (math.length - 1) + "@@"; });
  const html = window.marked ? marked.parse(text, {breaks: true}) : "<pre>" + esc(text) + "</pre>";
  return html.replace(/@@MATH(\d+)@@/g, (_, i) => esc(math[+i]));
}
const fmt = x => (Math.round(x * 100) / 100).toString();
function card(a) {
  const s = state[a.n] || (state[a.n] = {steps: a.draft.steps.slice(), comment: "", checked: false});
  const figs = list => list.map(src => `<img src="${src}" alt="figure">`).join("");
  const rows = a.rubric.map((c, k) => `
    <tr><td class="num">${k + 1}</td><td>${md(c.criterion)}</td><td class="num">${fmt(c.points)}</td>
    <td class="num">${fmt(a.draft.steps[k])}</td>
    <td class="num"><select data-n="${a.n}" data-k="${k}">${c.allowed.map(v =>
      `<option value="${v}" ${Math.abs(v - s.steps[k]) < 1e-9 ? "selected" : ""}>${fmt(v)}</option>`).join("")}</select></td></tr>`
  ).join("");
  const graders = a.graders.map(g => `<tr><td>${esc(g.name)}</td><td class="num">${fmt(g.points)}</td>
    <td>${g.steps.map(fmt).join(" · ")}</td></tr>`).join("");
  return `<section class="card" id="a${a.n}">
    <h2>Answer ${a.n} · ${esc(a.exam_id)} ${esc(a.item_id)}</h2>
    <div class="muted">${esc(a.kind)} · ${fmt(a.points)} points</div>
    <details><summary>Exam instructions and grading conventions</summary>${md(a.instructions)}
      <h3>Grading conventions</h3>${md(a.notes)}</details>
    <h3>Question</h3>${md(a.context)}${md(a.prompt)}${figs(a.question_figures)}
    <h3>Official solution</h3>${md(a.solution)}${figs(a.solution_figures)}
    <h3>Answer graded</h3><div class="answer">${md(a.answer)}</div>
    <h3>Points per step</h3>
    <table><tr><th class="num">Step</th><th>Criterion</th><th class="num">Max</th><th class="num">Draft</th>
      <th class="num">You</th></tr>${rows}
      <tr><th></th><th>Total</th><th class="num">${fmt(a.points)}</th><th class="num">${fmt(a.draft.points)}</th>
      <th class="num" id="total${a.n}"></th></tr></table>
    <p class="note"><b>Reason for the draft grade:</b> ${esc(a.draft.note)}</p>
    <details><summary>The graders' points</summary><table><tr><th>Grader</th><th class="num">Points</th>
      <th>Per step</th></tr>${graders}</table></details>
    <h3>Your check</h3>
    <textarea data-n="${a.n}" placeholder="Comment (optional)">${esc(s.comment)}</textarea>
    <label><input type="checkbox" data-check="${a.n}" ${s.checked ? "checked" : ""}> checked</label>
  </section>`;
}
function refresh(a) {
  const s = state[a.n];
  document.getElementById("total" + a.n).textContent = fmt(s.steps.reduce((x, y) => x + y, 0));
  document.querySelectorAll(`select[data-n="${a.n}"]`).forEach(el =>
    el.closest("td").classList.toggle("changed", Math.abs(+el.value - a.draft.steps[+el.dataset.k]) > 1e-9));
}
function progress() {
  const done = DATA.filter(a => state[a.n] && state[a.n].checked).length;
  document.getElementById("progress").textContent = `${done} of ${DATA.length} checked`;
  document.getElementById("nav").innerHTML = DATA.map(a =>
    `<a href="#a${a.n}" class="${state[a.n] && state[a.n].checked ? "done" : ""}">${a.n}</a>`).join("");
}
const cards = document.getElementById("cards");
cards.innerHTML = DATA.map(card).join("");
DATA.forEach(refresh);
if (window.renderMathInElement) renderMathInElement(cards, {throwOnError: false, delimiters: [
  {left: "$$", right: "$$", display: true}, {left: "\\[", right: "\\]", display: true},
  {left: "\\(", right: "\\)", display: false}, {left: "$", right: "$", display: false}]});
cards.addEventListener("change", e => {
  const t = e.target;
  if (t.dataset.k !== undefined) {
    const a = DATA.find(x => x.n === +t.dataset.n);
    state[a.n].steps[+t.dataset.k] = +t.value; state[a.n].checked = true;
    document.querySelector(`input[data-check="${a.n}"]`).checked = true; refresh(a);
  } else if (t.dataset.check !== undefined) { state[+t.dataset.check].checked = t.checked; }
  save();
});
cards.addEventListener("input", e => { if (e.target.tagName === "TEXTAREA") {
  state[+e.target.dataset.n].comment = e.target.value; save(); } });
document.getElementById("export").addEventListener("click", () => {
  const out = {};
  DATA.forEach(a => { const s = state[a.n]; if (s && s.checked) out[a.n] = {exam_id: a.exam_id, item_id: a.item_id,
    steps: s.steps, points: s.steps.reduce((x, y) => x + y, 0), max_points: a.points, note: s.comment}; });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 2)], {type: "application/json"}));
  link.download = "leo.json"; link.click();
});
progress();
</script>
</body>
</html>
"""


def main() -> None:
    global SAMPLE, DRAFT
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sample", choices=["check-50", "check-disputed"], default="check-50",
                        help="the 50 drawn answers, or the most disputed ones")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("draw")
    sub.add_parser("draw-disputed").add_argument("--count", type=int, default=25)
    sub.add_parser("sheet")
    sub.add_parser("compare").add_argument("--reference", default="draft.json")
    sub.add_parser("charts").add_argument("--reference", default="draft.json")
    for name in ("show", "graders"):
        sub.add_parser(name).add_argument("n", type=int)
    rec = sub.add_parser("record")
    rec.add_argument("n", type=int)
    rec.add_argument("points", type=float, nargs="+")
    rec.add_argument("--note", default="")
    args = parser.parse_args()
    SAMPLE = V / "samples" / f"{args.sample}.csv"
    DRAFT = V / "samples" / args.sample / "draft.json"
    if args.command == "draw":
        draw()
    elif args.command == "draw-disputed":
        draw_disputed(args.count)
    elif args.command == "show":
        show(args.n)
    elif args.command == "record":
        record(args.n, args.points, args.note)
    elif args.command == "compare":
        compare(args.reference)
    elif args.command == "sheet":
        sheet()
    elif args.command == "charts":
        charts(args.reference)
    else:
        graders(args.n)


if __name__ == "__main__":
    main()
