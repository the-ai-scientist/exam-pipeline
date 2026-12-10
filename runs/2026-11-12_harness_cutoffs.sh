#!/bin/zsh
# The first harness tool on the whole benchmark, night of 12 to 13 Nov 2026: every answer of baseline v2 that was cut
# off at the time limit is asked again, in the same run, with the continuation tool (docs/results/continuation.md). Each model gets
# a time limit just under the one of its server and, when it reaches it, one continuation in mode conclude: Kimi K2.7
# 590 s (CSCS ends requests after 10 min), Gemma 4 31B and Apertus v1.5 70B 290 s (5 min), and the RCP models
# GLM-5.3 Flash, DeepSeek V4.1 Flash and Qwen 3.6 35B 880 s, since two GLM answers of the pilot suggest that RCP now
# ends requests after about 15 minutes. DeepSeek runs under DeepSeek-V4.1-Flash-1017, the name the server lists since
# 11 Nov. Everything else is v2's: dataset, prompt, --images, 48,000 tokens. Answers cut off at the token limit in v2
# are not asked again.
#
# Asking again only the cut-off answers favours fast answers slightly, since a new answer replaces one that happened
# to be slow; the answers that finished in v2 keep their v2 grade when the two are combined.
#
# Three streams at the same time, 9 requests per minute in all (the server allows 15 per key): Kimi (8 at a time, as
# in v2), Gemma and Apertus 70B, and the RCP models. Each makes four passes, the later ones taking up what failed
# (from the partial files for a failed continuation). Then DeepSeek-V4.1-Flash-1017, shown the figures, grades the new
# answers, and the report. Expected six to seven hours, most of it Kimi's 185 answers.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-12_harness_cutoffs.sh
# Follow it with:                     tail -f results/harness-1/full/logs/night.log
# Keep the Mac on its charger with the lid open and on the same network. Ctrl-C or closing the window stops it; what is
# written is kept, and running it again continues where it stopped. Everything goes to results/harness-1/full/.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
D=problemdb/data
H=results/harness-1/full
LOG=$H/logs/night.log
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v2
PROMPT=2026-10-23.1
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
HARNESS=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude)
mkdir -p $H/logs $H/parts

if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

# Before any request: v2's dataset and prompt, and per model and run the parts whose v2 answer was cut off at the time
# limit, each the same question that v2 asked.
uv run python - $DATASET $PROMPT $H/parts <<'EOF' 2>&1 | stamp | tee -a $LOG
import glob, json, sys
from collections import defaultdict
from pathlib import Path
import exams, prompts

dataset, prompt, out = sys.argv[1:]
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != (dataset, prompt):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not {dataset} and "
             f"{prompt} as in v2; nothing was sent.")
hashes = {(i["exam_id"], i["item_id"]): i["question_hash"] for i in exams.load_items([Path("problemdb/data")], True)}
keys = {"CSCS-Inference/moonshotai/Kimi-K2.7-Code": "kimi", "CSCS-Inference/google/gemma-4-31B-it": "gemma",
        "CSCS-Inference/swiss-ai/Apertus-v1.5-70B": "apertus70", "RCP-AIaaS/zai-org/GLM-5.3-Flash": "glm",
        "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash": "deepseek", "RCP-AIaaS/Qwen/Qwen3.6-35B-A3B": "qwen"}
lists, changed = defaultdict(list), 0
for path in sorted(glob.glob("results/v2/*/answers/*/run*/*.json")):
    a = json.loads(Path(path).read_text(encoding="utf-8"))
    if a["model"] in keys and a["images"] and a["finish_reason"] == "time":
        if hashes.get((a["exam_id"], a["item_id"])) != a["question_hash"]:
            changed += 1
            continue
        lists[keys[a["model"]], a["run"]].append(f"{a['exam_id']}/{a['item_id']}")
if changed:
    sys.exit(f"{changed} cut-off answers are to questions that changed since v2; nothing was sent.")
for key in keys.values():
    for run in (1, 2):
        parts = sorted(lists[key, run])
        Path(out, f"{key}-run{run}.txt").write_text("".join(f"{p}\n" for p in parts), encoding="utf-8")
        print(f"{key} run {run}: {len(parts)} answers cut off at the time limit in v2")
all_parts = sorted({p for parts in lists.values() for p in parts})
Path(out, "all.txt").write_text("".join(f"{p}\n" for p in all_parts), encoding="utf-8")
print(f"{sum(map(len, lists.values()))} answers to {len(all_parts)} parts -> {out}")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1

solve() {  # key, model, time limit, requests at a time, per minute: both runs of one model, the parts it lost
  local key=$1 model=$2 limit=$3 parallel=$4 rate=$5 run
  for run in 1 2; do
    [[ -s $H/parts/$key-run$run.txt ]] || continue
    echo "=== $key run $run ($(date '+%H:%M'))"
    uv run python pipeline.py --timeout 660 --results $H solve $D --models $model --run $run \
      --items $H/parts/$key-run$run.txt --time-limit $limit --parallel $parallel --rate $rate $HARNESS 2>&1 | stamp
  done
}

passes() {  # the four passes of one stream, two minutes apart
  local stream=$1 pass
  for pass in 1 2 3 4; do
    echo "=== $stream: pass $pass ($(date '+%H:%M'))"
    $stream
    sleep 120
  done
}

kimi() { solve kimi CSCS-Inference/moonshotai/Kimi-K2.7-Code 590 8 2; }
cscs() {
  solve gemma CSCS-Inference/google/gemma-4-31B-it 290 8 3
  solve apertus70 CSCS-Inference/swiss-ai/Apertus-v1.5-70B 290 8 3
}
rcp() {
  solve glm RCP-AIaaS/zai-org/GLM-5.3-Flash 880 8 4
  solve deepseek RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017 880 8 4
  solve qwen RCP-AIaaS/Qwen/Qwen3.6-35B-A3B 880 8 4
}

{
  echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT"
  passes kimi &
  passes cscs &
  passes rcp &
  wait
  for try in 1 2; do  # the second try grades again what failed in the first
    sleep 60
    echo "=== grading try $try ($(date '+%H:%M'))"
    uv run python pipeline.py --timeout 660 --results $H grade $D --model $GRADER --items $H/parts/all.txt \
      --allow-draft --images --parallel 16 --rate 13 2>&1 | grep -v "^RCP\|^CSCS" | stamp
  done
  uv run python pipeline.py --results $H report $D --items $H/parts/all.txt --allow-draft 2>&1 | stamp
  echo "=== finished $(date '+%Y-%m-%d %H:%M')"
} >> $LOG 2>&1 &
echo "Running; follow it with:  tail -f $LOG"
wait
echo "Finished."
