"""The continuation pilot answer by answer (runs/2026-11-11_continuation_pilot.sh): what became of the parts that
Kimi K2.7, GLM-5.3 Flash and DeepSeek V4.1 Flash left empty at the time limit in baseline v2, graded both times by
DeepSeek V4.1 Flash shown the figures (in the pilot under its new name DeepSeek-V4.1-Flash-1017).

    uv run python runs/2026-11-11_continuation_parts.py [--pilot results/harness-1/pilot]

Kimi (folders think and conclude) answered with one continuation at most. Each answer falls in one group: finished
in the first request (as a third run would have, if the server was less busy than during v2: the control), written
only after the continuation (the only group the tool can take credit for), or still empty. GLM and DeepSeek (folder
no-limit) answered without a time limit: finished within 590 s (also the control), finished after 590 s (an answer
v2's limit would have cut off), or cut off at max_tokens. Per group: the number of answers, their mean share of the
part's points, the same parts' mean share in v2 run 1 and run 2, and the median time. Kimi's groups also give the
handover's length, the loop ratio of the reasoning handed over, and the second request's time to the first token
and reasoning length. Writes <pilot>/answers_vs_v2.csv and prints a summary; IDs and numbers only.
"""
import argparse
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from common import model_folder, slug  # noqa: E402

V2_GRADER = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash"  # the grader of v2
# The server lists DeepSeek V4.1 Flash as DeepSeek-V4.1-Flash-1017 since the evening of 11 Nov; it graded 60 answers
# of v2 like the old name (runs/2026-11-12_grader_1017_check.py), so it grades the pilot, and its answers are compared
# with the old name's answers of v2.
GRADER = "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017"
V2_NAMES = {GRADER: V2_GRADER}  # a model of the pilot -> its name in v2
V2 = ROOT / "results/v2/_reports/11-exams/items.csv"
V2_LIMIT = 590  # seconds, v2's time limit
NAMES = {"CSCS-Inference/moonshotai/Kimi-K2.7-Code": "Kimi K2.7", "RCP-AIaaS/zai-org/GLM-5.3-Flash": "GLM-5.3 Flash",
         "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash": "DeepSeek V4.1 Flash", GRADER: "DeepSeek V4.1 Flash"}
ARMS = ("think", "conclude", "conclude-590", "no-limit")  # conclude-590: runs/2026-11-12_conclude_590.sh


def grades(path: Path, grader: str) -> dict:
    """(model, exam, item, run) -> share of the part's points, from a report's items.csv, for the grader shown the
    figures and the models shown them; stale grades left out."""
    shares = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if (row["grader_model"], row["grader_images"], row["solver_images"], row["stale"]) == (grader, "True",
                                                                                                  "True", ""):
                shares[row["solver_model"], row["exam_id"], row["item_id"], int(row["run"])] = \
                    float(row["points"]) / float(row["max_points"])
    return shares


def group(answer: dict, arm: str) -> str:
    written = bool(answer["answer"].strip())
    if arm == "no-limit":
        if answer["finish_reason"] == "length":
            return "cut off at max_tokens"
        return "finished within 590 s" if answer["seconds"] <= V2_LIMIT else "finished after 590 s"
    if answer.get("first_finish_reason") != "time":
        return "finished in request 1"
    return "written after the continuation" if written else "still empty"


def median(values: list) -> float | str:
    values = [v for v in values if v is not None and v != ""]
    return round(statistics.median(values), 1) if values else ""


def mean(values: list) -> float | str:
    values = [v for v in values if v is not None and v != ""]
    return round(100 * sum(values) / len(values), 1) if values else ""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--pilot", type=Path, default=ROOT / "results/harness-1/pilot")
    parser.add_argument("--grader", default=GRADER, help="the grader of the pilot (default: %(default)s)")
    args = parser.parse_args()
    v2 = grades(V2, V2_GRADER)
    rows = []
    for arm in ARMS:
        reports = sorted((args.pilot / arm / "_reports").glob("*/items.csv"))
        if not reports:
            print(f"{arm}: no report yet")
            continue
        pilot = grades(reports[-1], args.grader)
        for (model, exam, item, run), share in sorted(pilot.items()):
            path = args.pilot / arm / exam / "answers" / model_folder(model, True) / f"run{run}" / f"{slug(item)}.json"
            answer = json.loads(path.read_text(encoding="utf-8"))
            rounds = answer.get("rounds", [])
            named = V2_NAMES.get(model, model)
            first, second = (rounds + [{}, {}])[:2]
            rows.append({
                "arm": arm, "model": NAMES.get(model, model), "exam_id": exam, "item_id": item,
                "group": group(answer, arm), "share": round(share, 3),
                "v2_run1": v2.get((named, exam, item, 1), ""), "v2_run2": v2.get((named, exam, item, 2), ""),
                "seconds": answer["seconds"], "requests": len(rounds) or 1,
                "completion_tokens": answer["usage"].get("completion_tokens", ""),
                "handover_chars": first.get("reasoning_chars", "") if second else "",
                "handover_loop_ratio": first.get("loop_ratio", "") if second else "",
                "request2_first_token_seconds": second.get("first_token_seconds", ""),
                "request2_reasoning_chars": second.get("reasoning_chars", ""),
                "request2_finish_reason": second.get("finish_reason", ""),
            })
    if not rows:
        sys.exit("No graded pilot answers yet.")
    out = args.pilot / "answers_vs_v2.csv"
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    by = defaultdict(list)
    for row in rows:
        by[row["arm"], row["model"], row["group"]].append(row)
    print(f"{'arm':<12} {'model':<20} {'group':<31} {'n':>3} {'score':>6} {'v2 r1':>6} {'v2 r2':>6} {'median s':>9}"
          f" {'handover':>9} {'loop':>5} {'2nd: 1st token s':>17} {'2nd: reasoning':>15}")
    for (arm, model, name), group_rows in sorted(by.items()):
        def column(key: str, group_rows: list = group_rows) -> list:  # bound now, not at call time
            return [r[key] for r in group_rows]

        print(f"{arm:<12} {model:<20} {name:<31} {len(group_rows):>3} {mean(column('share')):>6} "
              f"{mean(column('v2_run1')):>6} {mean(column('v2_run2')):>6} {median(column('seconds')):>9} "
              f"{median(column('handover_chars')):>9} {median(column('handover_loop_ratio')):>5} "
              f"{median(column('request2_first_token_seconds')):>17} {median(column('request2_reasoning_chars')):>15}")
    print("score, v2 r1, v2 r2: mean share of the part's points in %; the other columns are medians.")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
