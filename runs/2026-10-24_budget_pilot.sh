#!/bin/zsh
# Budget pilot to choose the token limit of the baseline v2, written on 24 October and run on 1 November 2026
# (see docs/history/history.md).
# At 16,000 tokens, DeepSeek V4.1 Flash, Qwen 3.6 and GLM-5.3 Flash wrote no answer on about a third of the parts.
# 15 of those parts per model are answered again at 32,000 and at 48,000 tokens, with about ten requests per model at
# a time as in a full run; the baseline takes the largest limit at which at most 5% of the answers reach the server's
# ten-minute limit. The same parts are also answered once at 16,000 tokens without the figures, to see whether the
# figures or the length of the calculations make the models reason that long. Kimi K2.7 answers 10 parts on which it
# reached the ten-minute limit, with only two requests at a time, to see whether the limit came from the load.
# About 145 requests and no grading; the rates add up to 13 per minute.
# Start it from the repository with:  caffeinate -is zsh runs/2026-10-24_budget_pilot.sh
# Running it again continues where it stopped. Everything goes to results/_archive/pilot_budget/, which git ignores.
set -u
# Ctrl-C or closing the window stops everything the script started. The requests run in the background, which a
# script's Ctrl-C alone does not reach, so they would go on without it. Answers already written are kept.
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1
D=problemdb/data
P=results/_archive/pilot_budget
LOG=$P/pilot.log
mkdir -p $P
COMMON=(--allow-draft --runs 1)
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash
QWEN=RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GLM=RCP-AIaaS/zai-org/GLM-5.3-Flash
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code

# The parts, drawn once with a fixed seed from the night run in results/v1/ and kept, so that a rerun uses the same ones.
if [ ! -f $P/parts_kimi.txt ]; then
  uv run python - results/v1 $P <<'EOF' >> $LOG 2>&1
import glob, json, random, sys
from collections import defaultdict
from pathlib import Path

results, out = Path(sys.argv[1]), Path(sys.argv[2])
empty, answered, parts = defaultdict(set), defaultdict(set), set()
for path in glob.glob(str(results / "*/answers/*/run*/*.json")):
    answer = json.loads(Path(path).read_text(encoding="utf-8"))
    key = f"{answer['exam_id']}/{answer['item_id']}"
    parts.add(key)
    answered[answer["model"]].add(key)
    if answer["finish_reason"] == "length" and not answer["answer"].strip():
        empty[answer["model"]].add(key)
draws = {"deepseek": ("RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash", 15, "empty answers"),
         "qwen": ("RCP-AIaaS/Qwen/Qwen3.6-35B-A3B", 15, "empty answers"),
         "glm": ("RCP-AIaaS/zai-org/GLM-5.3-Flash", 15, "empty answers"),
         "kimi": ("CSCS-Inference/moonshotai/Kimi-K2.7-Code", 10, "no answer in either run (ten-minute limit)")}
for name, (model, count, what) in draws.items():
    pool = sorted(empty[model]) if what == "empty answers" else sorted(parts - answered[model])
    chosen = random.Random(0).sample(pool, min(count, len(pool)))
    (out / f"parts_{name}.txt").write_text(f"# {count} of the {len(pool)} parts with {what} of {model} in the night "
                                           f"run of 23 October, drawn with seed 0\n" + "\n".join(chosen) + "\n")
    print(f"parts_{name}.txt: {len(chosen)} of {len(pool)} parts with {what}")
EOF
fi

echo "=== started $(date '+%H:%M')" >> $LOG
uv run python pipeline.py --results $P/kimi_parallel2 solve $D --models $KIMI --items $P/parts_kimi.txt \
  --max-tokens 16000 --parallel 2 --rate 1 --images $COMMON >> $P/kimi.log 2>&1 &
kimi=$!  # runs alongside all three conditions
for condition in 32000 48000 16000_text; do
  budget=${condition%_text}  # the token limit
  if [[ $condition == *_text ]]; then
    images=()  # the same parts without the figures
    label="$budget tokens without the figures"
  else
    images=(--images)
    label="$budget tokens"
  fi
  echo "=== $label ($(date '+%H:%M'))" >> $LOG
  pids=()
  for name model in deepseek $DEEPSEEK qwen $QWEN glm $GLM; do
    uv run python pipeline.py --results $P/$condition solve $D --models $model --items $P/parts_$name.txt \
      --max-tokens $budget --parallel 10 --rate 4 $images $COMMON >> $P/${name}_$condition.log 2>&1 &
    pids+=($!)
  done
  wait $pids  # the three models of this condition, before the next one starts
done
wait $kimi

# What happened to each request: answered, cut off without an answer, cut off with one, or ended by the time limit.
uv run python - $P <<'EOF' >> $LOG 2>&1
import glob, json, statistics, sys
from pathlib import Path

pilot = Path(sys.argv[1])
models = {"deepseek": "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash", "qwen": "RCP-AIaaS/Qwen/Qwen3.6-35B-A3B",
          "glm": "RCP-AIaaS/zai-org/GLM-5.3-Flash", "kimi": "CSCS-Inference/moonshotai/Kimi-K2.7-Code"}
print(f"{'model':28} {'limit':>9} {'asked':>5} {'answered':>8} {'empty':>5} {'cut, text':>9} {'no answer':>9} "
      f"{'median s':>8} {'max s':>6} {'max tokens':>10}")  # no answer: ended by the time limit or failed
for folder, budget in (("32000", "32000"), ("48000", "48000"), ("16000_text", "16000 txt"), ("kimi_parallel2", "16000")):
    for name in ("deepseek", "qwen", "glm", "kimi"):
        if (name == "kimi") != (folder == "kimi_parallel2"):
            continue
        asked = [l for l in (pilot / f"parts_{name}.txt").read_text().splitlines() if l and not l.startswith("#")]
        rows = []
        for key in asked:
            exam, item = key.split("/", 1)
            for path in glob.glob(str(pilot / folder / exam / "answers" / "*" / "run1" / f"{item}.json")):
                answer = json.loads(Path(path).read_text())
                if answer["model"] == models[name]:  # the folder also holds the other models' answers to shared parts
                    rows.append(answer)
        empty = sum(r["finish_reason"] == "length" and not r["answer"].strip() for r in rows)
        cut = sum(r["finish_reason"] == "length" and bool(r["answer"].strip()) for r in rows)
        seconds = [r["seconds"] for r in rows] or [0]
        tokens = [(r["usage"] or {}).get("completion_tokens") or 0 for r in rows] or [0]
        print(f"{name:28} {budget:>9} {len(asked):>5} {len(rows) - empty - cut:>8} {empty:>5} {cut:>9} "
              f"{len(asked) - len(rows):>9} {statistics.median(seconds):>8.0f} {max(seconds):>6.0f} {max(tokens):>10}")
print("16000 txt: the same parts as at 32000 and 48000, at 16,000 tokens without the figures")
EOF
echo "=== finished $(date '+%H:%M')" >> $LOG
