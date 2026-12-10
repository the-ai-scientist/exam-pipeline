#!/bin/zsh
# Baseline v2 of November 2026: the eight models of v1 answer every part of the question database again, twice, with
# a limit of 48,000 tokens or 590 seconds per answer (290 for Gemma 4 and Apertus), whichever comes first, instead of
# 16,000 tokens. An answer cut off at either limit is kept and graded on what it wrote. The budget pilot of 1 November
# (docs/archive/history.md) showed that at 16,000 tokens the reasoning models had stopped before writing. At 32,000,
# DeepSeek still left one of its 15 pilot parts empty and Qwen 3.6's longest answer came within 500 tokens of the
# limit; at 48,000 both answered all. The answers record their tokens, so their scores at 32,000 or 16,000 can be
# worked out from this run as well.
# CSCS ends Kimi's requests after ten minutes and those of Gemma 4 and Apertus 70B after five, and keeps nothing of
# them. Kimi gets 590 seconds, and so do the models on RCP, which has no such limit; Gemma and both Apertus models get
# 290, Apertus 8B too since its limit is not known. Dataset, prompt and models are those of v1. Nothing is graded
# here; the grader panel follows.
# Kimi K2.7, the slowest model, answers in its own stream with at most 8 requests at a time, and the other seven share
# the main stream; the two rates add up to 13 requests per minute. Each stream makes two passes over both runs, the
# second trying again what failed in the first, and a step that stops with an error is started again.
# Expected duration: 6 to 8 hours for the main stream, about 10 for Kimi.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-02_v2.sh
# Follow it with:                     tail -f results/v2/logs/*.log
# Keep the Mac on its charger with the lid open: closing the lid puts it to sleep whatever caffeinate says, and
# caffeinate -s works only on the charger.
# Ctrl-C or closing the window stops both streams and their requests. Answers already written are kept, and running
# the script again continues where it stopped. Everything goes to results/v2/, which git ignores.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP  # the requests run in the background, which Ctrl-C alone misses
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1  # write each log line at once, not in blocks
D=problemdb/data
V=results/v2
mkdir -p $V/logs
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v1
PROMPT=2026-10-23.1
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code
CSCS_MODELS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B,CSCS-Inference/google/gemma-4-31B-it,CSCS-Inference/swiss-ai/Apertus-v1.5-8B
RCP_MODELS=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash,RCP-AIaaS/zai-org/GLM-5.3-Flash,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
TEXT_MODEL=RCP-AIaaS/openai/gpt-oss-120b  # reads no images, so it answers only the parts without any figure
COMMON=(--allow-draft --max-tokens 48000)

# Before any request: the code is committed, so that the commit in the log is what ran, and the questions are those
# of v1, part by part.
if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi
uv run python - $DATASET $PROMPT <<'EOF' 2>&1 | tee -a $V/logs/main.log
import glob, json, sys
from pathlib import Path
import exams, prompts

dataset, prompt = sys.argv[1:]
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != (dataset, prompt):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not {dataset} and "
             f"{prompt} as in v1; nothing was sent.")
now = {(i["exam_id"], i["item_id"]): i["question_hash"] for i in exams.load_items([Path("problemdb/data")], True)}
v1 = {}
for path in glob.glob("results/v1/*/answers/*/run1/*.json"):  # the answers of v1
    answer = json.loads(Path(path).read_text(encoding="utf-8"))
    v1[answer["exam_id"], answer["item_id"]] = answer["question_hash"]
if now != v1:
    sys.exit(f"{sum(v1.get(key) != h for key, h in now.items())} of the {len(now)} parts differ from the questions of "
             f"v1; nothing was sent.")
print(f"{len(now)} parts, the same questions as in v1")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1

stamp() {  # each line with the time it was written, so that failures can be dated
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

step() {
  local label=$1 attempt
  shift
  for attempt in 1 2 3; do  # a step that stops with an error, as one did in v1 when the connection was lost
    sleep 60  # so that the previous step's requests have left the server's one-minute window
    echo "=== $label ($(date '+%H:%M'))"
    uv run python pipeline.py --results $V solve $D "$@" $COMMON 2>&1 | stamp
    (( ${pipestatus[1]} == 0 )) && return
    echo "=== $label stopped with an error (attempt $attempt of 3)"
    sleep 240
  done
}

main_stream() {
  for pass in 1 2; do  # the second pass tries again what failed in the first, for both runs alike
    step "pass $pass: CSCS models" --models $CSCS_MODELS --images --runs 2 --parallel 32 --rate 11 --time-limit 290
    step "pass $pass: RCP models" --models $RCP_MODELS --images --runs 2 --parallel 32 --rate 11 --time-limit 590
    step "pass $pass: gpt-oss" --models $TEXT_MODEL --no-figures --runs 2 --parallel 8 --rate 11 --time-limit 590
  done
}

kimi_stream() {
  for pass in 1 2; do
    step "pass $pass: Kimi" --models $KIMI --images --runs 2 --parallel 8 --rate 2 --time-limit 590
  done
}

echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT, $COMMON," \
  "--time-limit 290 for Gemma and Apertus and 590 for the others" | tee -a $V/logs/main.log >> $V/logs/kimi.log
echo "Running; follow it with:  tail -f $V/logs/*.log"
main_stream >> $V/logs/main.log 2>&1 &
kimi_stream >> $V/logs/kimi.log 2>&1 &
wait
echo "=== finished $(date '+%H:%M')" | tee -a $V/logs/main.log >> $V/logs/kimi.log
echo "Finished."
