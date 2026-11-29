"""Checks of the full RAG run's results, asked for by the review of docs/results/rag-full.md on 28 November 2026.

    uv run python runs/2026-11-28_rag_full_checks.py results/rag-full ../rag-corpus

Prints, with no exam or excerpt text:
- the parts whose solution the corpus intake found partly in a kept document (rag-corpus/manifest.csv, notes starting
  with "kept: shares … of the solution of …"), how many of their excerpts came from those documents, each model's
  score on them with and without excerpts, and the difference on the parts that ask for an explanation or a choice,
  on their exams and on the explanations once those parts are left out (95% paired bootstrap over the problems, as in
  runs/2026-11-26_rag_pilot_compare.py, from a generator of its own);
- Gemma's share of garbled answers in each arm, with a 95% bootstrap interval of the difference over the problems,
  which, unlike Fisher's test in runs/2026-11-27_rag_pilot_details.py, keeps the three runs of a part together;
- the documents of the corpus in use by kind, roughly, from their file names.
"""
import csv
import importlib.util
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis
from analysis import Report


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


compare = load("compare", "runs/2026-11-26_rag_pilot_compare.py")
details = load("details", "runs/2026-11-27_rag_pilot_details.py")
KEPT = re.compile(r"^kept: shares \d+% of the solution of ([0-9a-z., -]+?) \(")


def main() -> None:
    results, corpus = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    reports = sorted((results / "_reports").glob("*~bare+continue*"))
    before = Report(next(r for r in reports if r.name.endswith("~bare+continue")))
    after = Report(next(r for r in reports if "+rag" in r.name))
    parts = sorted(set(before.parts) & set(after.parts))
    models = sorted(set(before.graded) & set(after.graded))
    rng = np.random.default_rng(analysis.SEED + 2)

    manifest = [r for r in csv.DictReader((corpus / "manifest.csv").open(encoding="utf-8")) if r["use"] == "yes"]
    kept, flagged = set(), set()
    for row in manifest:
        found = KEPT.match(row["note"])
        if found:
            kept.add(row["path"])
            for item in found.group(1).split(", "):
                flagged |= {p for p in parts if p[0].startswith(row["course"] + "_") and p[1] == item}
    passages = json.loads((results / "passages.json").read_text(encoding="utf-8"))["parts"]
    print(f"{len(kept)} kept documents share part of the solution of {len(flagged)} parts")
    for exam, item in sorted(flagged):
        sources = [e["source"] for e in passages[f"{exam}/{item}"]]
        print(f"  {exam} {item}: {sum(s in kept for s in sources)} of its {len(sources)} excerpts from them")
    print("  score on these parts, without -> with excerpts")
    for model in models:
        print(f"    {model:<26}{before.score(model, sorted(flagged))[0]:6.1f} -> {after.score(model, sorted(flagged))[0]:5.1f}")
    groups = {"explanation or choice": [p for p in parts if compare.answer_type(before, p) == "explanation or choice"],
              **{exam.split("_")[0]: [p for p in parts if p[0] == exam] for exam in sorted({p[0] for p in flagged})},
              # added last on 29 November, so that the intervals above stay as they were
              "explanation": [p for p in parts if set(before.parts[p]["types"]) == {"explanation"}]}
    print("  difference with - without, with these parts and without them [95% interval]")
    for name, subset in groups.items():
        for model in models:
            whole = compare.paired(before, after, model, subset, rng)
            rest = compare.paired(before, after, model, [p for p in subset if p not in flagged], rng)
            print(f"    {name:<26}{model:<26}{whole[0]:+6.1f}   {rest[0]:+6.1f} [{rest[1]:+.1f}, {rest[2]:+.1f}]")

    rows = [r for r in details.read(results) if r["model"] == "gemma-4-31B-it"]
    per = defaultdict(lambda: [0, 0, 0, 0])  # problem: garbled with, answers with, garbled without, answers without
    for r in rows:
        key = (r["exam_id"], before.parts[(r["exam_id"], r["item"])]["problem"])
        i = 0 if r["arm"] == "with" else 2
        per[key][i] += r["garbled"]
        per[key][i + 1] += 1
    counts = np.array(list(per.values()), dtype=float)
    draws = np.random.default_rng(analysis.SEED).integers(0, len(counts), size=(analysis.DRAWS, len(counts)))
    sums = counts[draws].sum(axis=1)
    diff = 100 * (sums[:, 0] / sums[:, 1] - sums[:, 2] / sums[:, 3])
    total = counts.sum(axis=0)
    print(f"\nGemma garbled: with {total[0]:.0f}/{total[1]:.0f}, without {total[2]:.0f}/{total[3]:.0f}; difference "
          f"{100 * (total[0] / total[1] - total[2] / total[3]):+.1f} points of 100 [{np.percentile(diff, 2.5):+.1f}, "
          f"{np.percentile(diff, 97.5):+.1f}] over {len(counts)} problems")

    kinds = defaultdict(int)
    for row in manifest:
        name = row["path"].lower()
        if re.search(r"musterl|loesung|lösung|_ul_|muloe", name):
            kinds["exercise solutions"] += 1
        elif re.search(r"aufgabenstellung|übung|uebung|_u_|serien|hausübung|_ue\d", name):
            kinds["exercise statements"] += 1
        elif re.search(r"hilfsblatt|lecture|folien|slides|/2014-\d\d-|/vu \d", name):
            kinds["lectures, slides, aid sheets"] += 1
        else:
            kinds["the rest, mostly summaries"] += 1
    print(f"\nCorpus in use by kind, from the file names: {dict(kinds)}, {len(manifest)} documents")


if __name__ == "__main__":
    main()
