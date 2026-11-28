"""The RAG pilot in detail: what the excerpts cost, how consistent their effect is, and which documents they came from.

    uv run python runs/2026-11-27_rag_pilot_details.py results/rag-pilot

Reads the answers and grades of runs/2026-11-26_rag_pilot.sh directly and prints, per model, for the arm without
excerpts and the arm with them:
- how the answers ended: first request cut off at the time limit, still cut off after the continuation, empty,
  garbled (the detector of runs/2026-11-26_gemma_sampling.py), and the medians of seconds and of prompt and completion
  tokens per answer;
- the difference in score in each run separately, on all exams (and on each, for the pilot's two), and how many parts gain or lose more
  than 5% of their points on average over the runs;
- Gemma's score on its coherent answers, and a Fisher test of its garbled answers between the arms;
- per course, how many excerpts each document of the corpus supplied (rag-corpus/manifest.csv), and how often the
  answers of the arm with excerpts refer to an excerpt by its number in their reasoning or their answer.
A score is the share of the points of the graded answers, as in runs/2026-11-26_rag_pilot_compare.py, whose paired
bootstrap gives the intervals. No exam text is printed.
"""

import csv
import importlib.util
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from math import comb
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import strip_thinking

_spec = importlib.util.spec_from_file_location("gemma_sampling", ROOT / "runs" / "2026-11-26_gemma_sampling.py")
gemma_sampling = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gemma_sampling)

GRADER = "RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images"
CORPUS = ROOT.parent / "rag-corpus"
# an excerpt named by its number: "[2]", "excerpt 3", "Auszug [1]"
NUMBERED = re.compile(r"\[([1-9])\]|(?:excerpt|Auszug|Ausschnitt)\s*\(?\[?([1-9])", re.IGNORECASE)


def read(results: Path) -> list[dict]:
    """One row per answer: its model, arm, exam, run, part, grade and how it ended."""
    rows = []
    for path in sorted(results.glob("*/answers/*/run*/*.json")):
        if path.name.endswith(".partial.json"):
            continue
        exam_folder, folder, run = path.parts[-5], path.parts[-3], path.parts[-2]
        a = json.loads(path.read_text(encoding="utf-8"))
        grade = results / exam_folder / "grades" / GRADER / folder / run / path.name
        g = json.loads(grade.read_text(encoding="utf-8")) if grade.exists() else None
        text = strip_thinking(a.get("answer") or "")
        usage = a.get("usage") or {}
        rows.append({"model": folder.split("~")[0].split("_")[-1], "arm": "with" if "+rag" in folder else "without",
                     "exam": exam_folder.split("_")[0], "exam_id": a["exam_id"], "item": a["item_id"], "run": run,
                     "points": g["points"] if g else None, "max": g["max_points"] if g else None,
                     "empty": not text.strip(), "first": a.get("first_finish_reason"), "final": a.get("finish_reason"),
                     "seconds": a.get("seconds") or 0, "prompt": usage.get("prompt_tokens") or 0,
                     "completion": usage.get("completion_tokens") or 0,
                     "garbled": bool(text and gemma_sampling.kinds(text)), "answer": text,
                     "reasoning": " ".join(t.get("reasoning") or "" for t in a.get("trace") or [])})
    return rows


def fisher(a: int, b: int, c: int, d: int) -> float:
    """Two-sided p-value of Fisher's exact test on the table [[a, b], [c, d]] (written out, so that the script needs no
    scipy, which only the rag extra brings)."""
    n1, n2, k = a + b, c + d, a + c
    prob = [comb(n1, x) * comb(n2, k - x) / comb(n1 + n2, k) for x in range(max(0, k - n2), min(k, n1) + 1)]
    observed = comb(n1, a) * comb(n2, c) / comb(n1 + n2, k)
    return min(1.0, sum(q for q in prob if q <= observed * (1 + 1e-9)))


def pick(rows: list[dict], run: str, exam: str | None) -> list[dict]:
    """The rows of one run, on one exam or (None) on both."""
    return [r for r in rows if r["run"] == run and exam in (None, r["exam"])]


def score(rows: list[dict]) -> float:
    graded = [r for r in rows if r["points"] is not None]
    return 100 * sum(r["points"] for r in graded) / sum(r["max"] for r in graded) if graded else float("nan")


def main() -> None:
    results = Path(sys.argv[1]).resolve()
    rows = read(results)
    by = defaultdict(list)
    for r in rows:
        by[(r["model"], r["arm"])].append(r)
    models = sorted({r["model"] for r in rows})

    print("How the answers ended, per model and arm (counts of answers)")
    print(f"  {'model':<26}{'arm':<9}{'answers':>7}{'score':>7}{'cut':>5}{'still':>6}{'empty':>6}{'garbled':>8}"
          f"{'seconds':>8}{'prompt':>8}{'completion':>11}")
    for model in models:
        for arm in ("without", "with"):
            rs = by[(model, arm)]
            print(f"  {model:<26}{arm:<9}{len(rs):>7}{score(rs):>6.1f}%{sum(r['first'] == 'time' for r in rs):>5}"
                  f"{sum(r['final'] in ('time', 'length') for r in rs):>6}{sum(r['empty'] for r in rs):>6}"
                  f"{sum(r['garbled'] for r in rs):>8}{statistics.median(r['seconds'] for r in rs):>8.0f}"
                  f"{statistics.median(r['prompt'] for r in rs):>8.0f}"
                  f"{statistics.median(r['completion'] for r in rs):>11.0f}")
    print("  cut: first request cut off at the time limit; still: cut off after the continuation too; seconds and"
          " tokens: medians per answer")

    exams = sorted({r["exam_id"].split("_")[0] for rs in by.values() for r in rs})
    shown = [None] + (exams if len(exams) <= 2 else [])  # each exam too only for the pilot's two
    print("\nDifference in score (with - without) in each run: " + " | ".join(["all exams", *exams][:len(shown)]))
    runs = sorted({r["run"] for r in rows}, key=lambda run: int(run[3:]))  # run1, run2, … as many as were answered
    for model in models:
        cells = []
        for run in runs:
            cells.append(" | ".join(f"{score(pick(by[(model, 'with')], run, e)) - score(pick(by[(model, 'without')], run, e)):+5.1f}"
                                    for e in shown))
        print(f"  {model:<26}" + "    ".join(f"{run}: {c}" for run, c in zip(runs, cells)))

    print("\nParts that gain or lose more than 5% of their points with excerpts (mean over the runs)")
    for model in models:
        mean = {}
        for arm in ("without", "with"):
            shares = defaultdict(list)
            for r in by[(model, arm)]:
                if r["points"] is not None:
                    shares[(r["exam_id"], r["item"])].append(r["points"] / r["max"])
            mean[arm] = {k: sum(v) / len(v) for k, v in shares.items()}
        d = [mean["with"][k] - mean["without"][k] for k in set(mean["with"]) & set(mean["without"])]
        print(f"  {model:<26}gain {sum(x > 0.05 for x in d):>2}   same {sum(abs(x) <= 0.05 for x in d):>2}"
              f"   lose {sum(x < -0.05 for x in d):>2}")

    gemma = gemma_sampling.GEMMA
    if (gemma, "with") in by:
        counts = {arm: (sum(r["garbled"] for r in by[(gemma, arm)]), len(by[(gemma, arm)])) for arm in ("with", "without")}
        p = fisher(*(x for g, n in counts.values() for x in (g, n - g)))
        print(f"\nGemma garbled: with {counts['with'][0]}/{counts['with'][1]}, without "
              f"{counts['without'][0]}/{counts['without'][1]} (Fisher p = {p:.3f}); on its coherent answers it scores "
              + ", ".join(f"{score([r for r in by[(gemma, arm)] if not r['garbled']]):.1f}% {arm}"
                          for arm in ("without", "with")))

    passages = json.loads((results / "passages.json").read_text(encoding="utf-8"))["parts"]
    with (CORPUS / "manifest.csv").open(encoding="utf-8") as f:
        used = [row for row in csv.DictReader(f) if row["use"] == "yes"]
    mentions = Counter()
    for r in rows:
        if r["arm"] == "with":
            excerpts = passages.get(f"{r['exam_id']}/{r['item']}", [])
            for n in {int(m.group(1) or m.group(2)) for m in NUMBERED.finditer(r["answer"] + " " + r["reasoning"])}:
                if n <= len(excerpts):
                    mentions[excerpts[n - 1]["source"]] += 1
    for course in sorted({c for row in used for c in row["course"].split("+")}):
        keys = [k for k in passages if k.split("/")[0].split("_")[0] == course]
        supplied = Counter(e["source"] for k in keys for e in passages[k])
        top = Counter(passages[k][0]["source"] for k in keys)
        docs = sorted((row for row in used if course in row["course"].split("+")), key=lambda d: -supplied[d["path"]])
        print(f"\n{course}: {len(keys)} parts, {sum(supplied.values())} excerpts from {sum(supplied[d['path']] > 0 for d in docs)}"
              f" of {len(docs)} documents")
        print(f"  {'excerpts':>8}{'parts':>6}{'first':>6}{'pages':>6}{'named':>6}  document")
        for d in docs:
            path = d["path"]
            print(f"  {supplied[path]:>8}{sum(any(e['source'] == path for e in passages[k]) for k in keys):>6}"
                  f"{top[path]:>6}{d['pages']:>6}{mentions[path]:>6}  {path}")
    print("  first: parts where it supplied the first excerpt; named: how often an answer of the arm with excerpts"
          " names one of its excerpts by number, in its reasoning or its text, once per answer and excerpt")

    print("\nAnswers that name an excerpt by its number, in the reasoning | in the answer's text")
    for model in models:
        print(f"  {model:<26}" + "   ".join(
            f"{arm} {sum(bool(NUMBERED.search(r['reasoning'])) for r in by[(model, arm)]):>3}"
            f" | {sum(bool(NUMBERED.search(r['answer'])) for r in by[(model, arm)]):>3} of {len(by[(model, arm)])}"
            for arm in ("without", "with")))


if __name__ == "__main__":
    main()
