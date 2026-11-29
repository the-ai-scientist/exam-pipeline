"""A hand check of the full RAG run on the explanations and choices, 29 November 2026: when the grader scores an
answer higher with the excerpts, is it the better answer, or only closer in wording to the solution?

    uv run python runs/2026-11-29_rag_hand_check.py draw                  # 30 pairs -> results/rag-full/hand-check/
    uv run python runs/2026-11-29_rag_hand_check.py show 7                # pair 7, blind: question, solution, A and B
    uv run python runs/2026-11-29_rag_hand_check.py record 7 B substance --note "..."   # -> hand-check/draft.json
    uv run python runs/2026-11-29_rag_hand_check.py compare               # unblinds and counts
    uv run python runs/2026-11-29_rag_hand_check.py sheet                 # the review sheet -> hand-check/sheet.html
    uv run python runs/2026-11-29_rag_hand_check.py compare --reference leo.json        # against the checked verdicts

A pair is one model's two answers to the same part in the same run, without and with the excerpts. Drawn from the
parts that ask for an explanation or a choice, leaving out the three parts whose answer a kept document contains
(their gain is explained) and pairs in which either answer is garbled (they differ for another reason): 6 pairs per
model in which the grader gave the answer with excerpts at least a quarter of the part's points more ("gain"), and 6
pairs in which it gave it no more ("control"), at most one pair per part, in a shuffled order. Each pair is shown as
answers A and B in a random order, with the words "excerpt" and "Auszug" and citations such as "[2]" masked and
without the grader's points, so that the verdict is made before the arm is known. The verdict names the better
answer against the solution (A, B or same) and what makes the difference: substance (more correct or complete in a
way any expert would accept), course (the course's own items or definitions, where the other answer is defensible but
not what the course teaches), wording (the same content, closer to the solution's terms), or none.
Everything with exam text stays in results/ (git-ignored); compare prints counts only.
"""
import argparse
import contextlib
import csv
import importlib.util
import io
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import exams
import images
from analysis import Report
from common import read_json, slug, write_json


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare_script = load("compare_script", "runs/2026-11-26_rag_pilot_compare.py")
details = load("details", "runs/2026-11-27_rag_pilot_details.py")
check_sample = load("check_sample", "runs/2026-11-04_check_sample.py")

RESULTS = ROOT / "results" / "rag-full"
OUT = RESULTS / "hand-check"
PAIRS = OUT / "pairs.csv"
DATA = ROOT / "problemdb" / "data"
SEED = 29
MODELS = ("DeepSeek-V4.1-Flash-1017", "Qwen3.6-35B-A3B", "gemma-4-31B-it", "Apertus-v1.5-70B")
GAINS_PER_MODEL, CONTROLS, GAIN = 6, 6, 0.25
FLAGGED = {("verkehrsplanung-verkehr-i_2020_fs", "4.a"), ("verkehrsplanung-verkehr-i_2020_fs", "5.d"),
           ("wasserbau_2024_hs", "1.13")}
MASKS = [(re.compile(r"\b[Ee]xcerpts?\b"), "[source]"), (re.compile(r"\bAusz(ug|üge)\w*", re.IGNORECASE), "[source]"),
         (re.compile(r"\[[1-5]\]"), "[·]")]
BETTER, DIFFERENCE = ("A", "B", "same"), ("substance", "course", "wording", "none")


def answer_file(exam_id: str, item: str, run: str, model: str, arm: str) -> str:
    for path in sorted(RESULTS.glob(f"{exam_id}/answers/*/{run}/{slug(item)}.json")):
        folder = path.parts[-3]
        if folder.split("~")[0].split("_")[-1] == model and ("+rag" in folder) == (arm == "with"):
            return str(path.relative_to(ROOT))
    sys.exit(f"No answer of {model} ({arm}) to {exam_id} {item} {run}")


def draw() -> None:
    report = Report(RESULTS / "_reports" / "10-exams~bare+continue")
    rows = [r for r in details.read(RESULTS) if r["points"] is not None]
    arms = {(r["model"], r["exam_id"], r["item"], r["run"], r["arm"]): r for r in rows}
    pairs = []
    for (model, exam_id, item, run, arm), without in arms.items():
        with_ = arms.get((model, exam_id, item, run, "with"))
        if arm != "without" or with_ is None or (exam_id, item) in FLAGGED or without["garbled"] or with_["garbled"]:
            continue
        if compare_script.answer_type(report, (exam_id, item)) != "explanation or choice":
            continue
        gain = (with_["points"] - without["points"]) / without["max"]
        group = "gain" if gain >= GAIN else "control" if gain <= 0 else None
        if group:
            pairs.append({"group": group, "model": model, "exam_id": exam_id, "item": item, "run": run,
                          "points_without": without["points"], "points_with": with_["points"], "max": without["max"]})
    rng = random.Random(SEED)
    rng.shuffle(pairs)
    chosen, used = [], set()

    def take(group: str, model: str | None, count: int) -> None:
        for p in pairs:
            if count and p["group"] == group and model in (None, p["model"]) and (p["exam_id"], p["item"]) not in used:
                chosen.append(p)
                used.add((p["exam_id"], p["item"]))
                count -= 1

    for model in MODELS:
        take("gain", model, GAINS_PER_MODEL)
    for model in MODELS:  # the controls spread over the models, then any model
        take("control", model, CONTROLS // len(MODELS))
    take("control", None, CONTROLS + len(MODELS) * GAINS_PER_MODEL - len(chosen))
    rng.shuffle(chosen)
    for n, p in enumerate(chosen, 1):
        p["n"] = n
        p["a_is"] = rng.choice(["without", "with"])
        for arm in ("without", "with"):
            p[f"answer_{arm}"] = answer_file(p["exam_id"], p["item"], p["run"], p["model"], arm)
    OUT.mkdir(parents=True, exist_ok=True)
    with PAIRS.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(chosen[0]))
        writer.writeheader()
        writer.writerows(chosen)
    print(f"{len(chosen)} pairs from {len({(p['exam_id'], p['item']) for p in chosen})} parts "
          f"({Counter(p['group'] for p in chosen)}) -> {PAIRS.relative_to(ROOT)}; "
          f"drawn from {len(pairs)} pairs ({Counter(p['group'] for p in pairs)})")


def read_pairs() -> list[dict]:
    with PAIRS.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def items() -> dict:
    with contextlib.redirect_stdout(io.StringIO()):
        return {(i["exam_id"], i["item_id"]): i for i in exams.load_items([DATA], True)}


def masked(path: str) -> str:
    text = check_sample.compact(details.strip_thinking(read_json(ROOT / path).get("answer") or ""))
    for pattern, replacement in MASKS:
        text = pattern.sub(replacement, text)
    return text


def blind(p: dict) -> tuple[str, str]:
    """Answers A and B of a pair, in the pair's random order."""
    first, second = ("without", "with") if p["a_is"] == "without" else ("with", "without")
    return masked(p[f"answer_{first}"]), masked(p[f"answer_{second}"])


def notes_on(notes: str, item: str) -> str:
    """The sentences of the exam's notes that name this part (as 4.2, 2.b or 2b); the rest is about other parts."""
    names = {item, item.replace(".", "")}
    sentences = re.split(r"(?<=[.;])\s+", notes or "")
    return " ".join(s for s in sentences if any(re.search(rf"(?<![\w.]){re.escape(n)}(?![\w])", s) for n in names))


def show(n: int) -> None:
    p = read_pairs()[n - 1]
    item = items()[(p["exam_id"], p["item"])]
    question, grading = item["question"], item["grading"]
    a, b = blind(p)
    print(f"=== Pair {n}: {p['exam_id']} {p['item']} ({question['points']} points)\n")
    for label, text in (("Instructions", question["instructions"]), ("Context", question["context"]),
                        ("Question", question["prompt"]), ("Solution", grading["solution"]),
                        ("Notes on this part", notes_on(grading["notes"], p["item"]))):
        if text:
            print(f"--- {label}\n{text}\n")
    print("--- Grading scheme")
    for c in grading["rubric"]:
        print(f"[{c['points']} points, allowed {c['allowed']}] {c['criterion']}")
    for what, files in (("question", question["figures"]), ("solution", grading["solution_figures"])):
        for file in files:
            print(f"{what} figure: {Path(item['exam_dir']) / file}")
    print(f"\n--- Answer A\n{a}\n\n--- Answer B\n{b}")


def record(n: int, better: str, difference: str, note: str) -> None:
    path = OUT / "draft.json"
    verdicts = read_json(path) if path.exists() else {}
    verdicts[str(n)] = {"better": better, "difference": difference, "note": note}
    write_json(path, verdicts)
    print(f"pair {n}: {better}, {difference} ({len(verdicts)} of {len(read_pairs())} recorded)")


def unblinded(p: dict, verdict: dict) -> str:
    """Which arm the verdict prefers: with, without or same."""
    if verdict["better"] == "same":
        return "same"
    other = "with" if p["a_is"] == "without" else "without"
    return p["a_is"] if verdict["better"] == "A" else other


def compare(reference: str) -> None:
    verdicts = read_json(OUT / reference)
    counts = Counter()
    for p in read_pairs():
        v = verdicts.get(p["n"])
        if v is None:
            continue
        preferred = unblinded(p, v)
        counts[(p["group"], preferred, v["difference"] if preferred != "same" else "none")] += 1
        counts[(p["group"], p["model"], preferred)] += 1
    total = Counter(p["group"] for p in read_pairs())
    print(f"verdicts from {reference}: {sum(1 for p in read_pairs() if p['n'] in verdicts)} of {sum(total.values())}")
    for group in ("gain", "control"):
        print(f"\n{group} pairs ({total[group]}): the grader gave the answer with excerpts "
              f"{'at least a quarter of the points more' if group == 'gain' else 'no more points'}")
        for preferred in ("with", "same", "without"):
            for difference in DIFFERENCE:
                if counts[(group, preferred, difference)]:
                    print(f"  better: {preferred:8s} difference: {difference:10s} {counts[(group, preferred, difference)]}")
        for model in MODELS:
            cells = [f"{preferred} {counts[(group, model, preferred)]}" for preferred in ("with", "same", "without")]
            print(f"  {model:26s} " + ", ".join(cells))


def sheet() -> None:
    """The review sheet: per pair the question, solution and grading scheme, answers A and B, the draft verdict with
    its note, and behind a toggle which answer had the excerpts and the grader's points. The reviewer agrees or sets
    another verdict, and exports leo.json, which `compare --reference leo.json` reads. A local file in results/."""
    drafts, all_items = read_json(OUT / "draft.json"), items()
    pairs = []
    for p in read_pairs():
        item = all_items[(p["exam_id"], p["item"])]
        question, grading = item["question"], item["grading"]
        a, b = blind(p)
        points = {"without": p["points_without"], "with": p["points_with"]}
        other = "with" if p["a_is"] == "without" else "without"
        pairs.append({
            "n": p["n"], "part": f"{p['exam_id']} {p['item']}", "points": question["points"],
            "instructions": question["instructions"], "context": question["context"], "prompt": question["prompt"],
            "solution": grading["solution"], "notes": grading["notes"],
            "rubric": [{"points": c["points"], "allowed": c["allowed"], "criterion": c["criterion"]}
                       for c in grading["rubric"]],
            "figures": [images.file_url(Path(item["exam_dir"]) / f) for f in question["figures"]],
            "solution_figures": [images.file_url(Path(item["exam_dir"]) / f) for f in grading["solution_figures"]],
            "a": a, "b": b, "draft": drafts.get(p["n"]),
            "reveal": f"A is {p['a_is']} the excerpts ({points[p['a_is']]} of {p['max']} points), B is {other} "
                      f"({points[other]} points); grader DeepSeek V4.1 Flash 1017"})
    data = json.dumps(pairs, ensure_ascii=False).replace("</", "<\\/")  # no '</script>' inside the data
    out = OUT / "sheet.html"
    out.write_text(SHEET.replace("/*DATA*/", data), encoding="utf-8")
    print(f"{len(pairs)} pairs -> {out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB); open it in a browser")


SHEET = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>RAG hand check</title>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.css">
<script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/katex.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/KaTeX/0.16.9/contrib/auto-render.min.js"></script>
<script src="https://cdnjs.cloudflare.com/ajax/libs/marked/4.3.0/marked.min.js"></script>
<style>
  :root { --ink: #1f1f1d; --muted: #6b6a66; --line: #dddcd7; --surface: #fbfbf9; --card: #fff; --blue: #2a78d6; }
  body { font: 15px/1.55 -apple-system, system-ui, sans-serif; color: var(--ink); background: var(--surface);
         margin: 0 auto; max-width: 1200px; padding: 24px; }
  h1 { font-size: 22px; margin: 0 0 4px; } .muted { color: var(--muted); }
  .pair { background: var(--card); border: 1px solid var(--line); border-radius: 8px; padding: 18px 22px; margin: 18px 0; }
  .pair.done { border-left: 5px solid var(--blue); }
  .answers { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .answer { border: 1px solid var(--line); border-radius: 6px; padding: 10px 14px; overflow-x: auto; }
  .label { font-weight: 600; font-size: 13px; text-transform: uppercase; color: var(--muted); margin-top: 12px; }
  .verdict { background: #eef4fc; border-radius: 6px; padding: 10px 14px; margin-top: 12px; }
  img { max-width: 100%; } details { margin-top: 10px; } textarea { width: 100%; }
  .bar { position: sticky; top: 0; background: var(--surface); padding: 8px 0; border-bottom: 1px solid var(--line); }
</style>
</head>
<body>
<h1>RAG hand check</h1>
<p class="muted">Each pair is one model's two answers to the same part in the same run, without and with the excerpts,
shown as A and B in a random order. For each pair: which answer is better on substance against the solution, and what
makes the difference (substance, course, wording, none). Agree with the draft verdict or set your own, tick the pair as
checked, then export. Open "which is which" only after deciding.</p>
<div class="bar"><span id="progress"></span> · <button onclick="exportJson()">Export leo.json</button></div>
<div id="pairs"></div>
<script>
const PAIRS = /*DATA*/;
const KEY = "rag-hand-check-leo";
const saved = JSON.parse(localStorage.getItem(KEY) || "{}");
const md = s => s ? marked.parse(s) : "";
function store() { localStorage.setItem(KEY, JSON.stringify(saved)); progress(); }
function progress() {
  const done = PAIRS.filter(p => saved[p.n] && saved[p.n].checked).length;
  document.getElementById("progress").textContent = `${done} of ${PAIRS.length} checked`;
  PAIRS.forEach(p => document.getElementById("pair" + p.n).classList.toggle("done", !!(saved[p.n] && saved[p.n].checked)));
}
function select(name, options, value, n, field) {
  return `<select onchange="set(${n}, '${field}', this.value)">` +
    options.map(o => `<option ${o === value ? "selected" : ""}>${o}</option>`).join("") + "</select>";
}
function set(n, field, value) { saved[n] = saved[n] || {}; saved[n][field] = value; store(); }
function exportJson() {
  const out = {};
  PAIRS.forEach(p => {
    const d = p.draft || {}, s = saved[p.n] || {};
    out[p.n] = {better: s.better || d.better, difference: s.difference || d.difference,
                note: s.note !== undefined ? s.note : (d.note || ""), checked: !!s.checked};
  });
  const blob = new Blob([JSON.stringify(out, null, 1)], {type: "application/json"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "leo.json"; a.click();
}
document.getElementById("pairs").innerHTML = PAIRS.map(p => {
  const d = p.draft || {}, s = saved[p.n] || {};
  const figs = (list, what) => list.map(f => `<img src="${f}" alt="${what} figure">`).join("");
  return `<div class="pair" id="pair${p.n}">
    <h2>Pair ${p.n} <span class="muted">· ${p.part} · ${p.points} points</span></h2>
    ${p.instructions ? `<div class="label">Instructions</div>${md(p.instructions)}` : ""}
    ${p.context ? `<div class="label">Context</div>${md(p.context)}` : ""}
    <div class="label">Question</div>${md(p.prompt)}${figs(p.figures, "question")}
    <details><summary>Solution and grading scheme</summary>${md(p.solution)}${figs(p.solution_figures, "solution")}
      ${p.notes ? `<div class="label">Notes</div>${md(p.notes)}` : ""}
      <ul>${p.rubric.map(c => `<li>[${c.points} points, allowed ${c.allowed.join(", ")}] ${c.criterion}</li>`).join("")}</ul>
    </details>
    <div class="answers"><div class="answer"><div class="label">Answer A</div>${md(p.a)}</div>
      <div class="answer"><div class="label">Answer B</div>${md(p.b)}</div></div>
    <div class="verdict"><b>Draft verdict:</b> better ${d.better || "–"}, difference ${d.difference || "–"}.
      ${d.note ? `<span class="muted">${d.note}</span>` : ""}<br>
      Your verdict: better ${select("better", ["A", "B", "same"], s.better || d.better, p.n, "better")}
      difference ${select("difference", ["substance", "course", "wording", "none"], s.difference || d.difference, p.n, "difference")}
      <label><input type="checkbox" ${s.checked ? "checked" : ""} onchange="set(${p.n}, 'checked', this.checked)"> checked</label>
      <textarea rows="2" placeholder="note" onchange="set(${p.n}, 'note', this.value)">${s.note || ""}</textarea>
      <details><summary>Which is which</summary>${p.reveal}</details></div>
  </div>`;
}).join("");
renderMathInElement(document.body, {delimiters: [{left: "$$", right: "$$", display: true},
  {left: "$", right: "$", display: false}, {left: "\\(", right: "\\)", display: false},
  {left: "\\[", right: "\\]", display: true}], throwOnError: false});
progress();
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("draw")
    sub.add_parser("sheet")
    sub.add_parser("show").add_argument("n", type=int)
    sub.add_parser("compare").add_argument("--reference", default="draft.json")
    rec = sub.add_parser("record")
    rec.add_argument("n", type=int)
    rec.add_argument("better", choices=BETTER)
    rec.add_argument("difference", choices=DIFFERENCE)
    rec.add_argument("--note", default="")
    args = parser.parse_args()
    if args.command == "draw":
        draw()
    elif args.command == "show":
        show(args.n)
    elif args.command == "record":
        if (args.better == "same") != (args.difference == "none"):
            sys.exit("'same' goes with the difference 'none', and only with it.")
        record(args.n, args.better, args.difference, args.note)
    elif args.command == "compare":
        compare(args.reference)
    else:
        sheet()


if __name__ == "__main__":
    main()
