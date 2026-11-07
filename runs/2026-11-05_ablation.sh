#!/bin/zsh
# The figure ablation of November 2026: DeepSeek V4.1 Flash and Qwen 3.6 35B answer the 164 parts with figures in the
# question again, twice, without the figures. Nothing replaces them, not even a description, and the note that names
# the images is left out too; the question's text stays as in v2, so it may still refer to a figure the model does not
# see. Everything else is v2's: dataset, prompt, 48,000 tokens or 590 seconds per answer, and the grader, DeepSeek
# shown the figures of the question and of the solution, so that only what the model saw changes. A part scored about
# as well without its figures did not need them; a part scored much lower needs them, and the model was reading them.
# Without the figures the models also reason for less time (Qwen: a median of 61 s against 246 s in the budget pilot),
# so fewer answers reach the time limit, and the written answers are to be compared as well as the scores.
# Both models run on RCP and share one stream at 13 requests per minute; the server allows 15 per key, and nothing
# else is running. Two passes over both runs, the second trying again what failed in the first, then two grading tries
# and the report. In v2 these answers took 42 hours of answer time in all, about 1.3 hours at 32 at a time, and a
# grade a median of 14 s: expected about two to two and a half hours.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-05_ablation.sh
# Follow it with:                     tail -f results/ablation/logs/ablation.log
# Keep the Mac on its charger with the lid open and on the same network, since requests hang on a dead connection
# after a network change. Ctrl-C or closing the window stops it and its requests; answers and grades already written
# are kept, and running it again continues where it stopped. Everything goes to results/ablation/, which git ignores.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP  # the requests run in the background, which Ctrl-C alone misses
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1  # write each log line at once, not in blocks
D=problemdb/data
A=results/ablation
LOG=$A/logs/ablation.log
PARTS=$A/parts.txt  # the 164 parts, written below
mkdir -p $A/logs
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v2
PROMPT=2026-10-23.1
MODELS=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash
COMMON=(--allow-draft --items $PARTS)

if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {  # each line with the time it was written, so that failures can be dated
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

# Before any request: the dataset and prompt of v2, and the parts with figures in the question, each the same
# question that v2 answered.
uv run python - $DATASET $PROMPT $PARTS <<'EOF' 2>&1 | stamp | tee -a $LOG
import glob, json, sys
from pathlib import Path
import exams, prompts

dataset, prompt, out = sys.argv[1:]
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != (dataset, prompt):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not {dataset} and "
             f"{prompt} as in v2; nothing was sent.")
items = [i for i in exams.load_items([Path("problemdb/data")], True) if i["question"]["figures"]]
v2 = {}
for path in glob.glob("results/v2/*/answers/*/run1/*.json"):  # the answers of v2
    answer = json.loads(Path(path).read_text(encoding="utf-8"))
    v2[answer["exam_id"], answer["item_id"]] = answer["question_hash"]
changed = [i for i in items if v2.get((i["exam_id"], i["item_id"])) != i["question_hash"]]
if changed:
    sys.exit(f"{len(changed)} of the {len(items)} parts differ from the questions of v2; nothing was sent.")
Path(out).write_text("".join(f"{i['exam_id']}/{i['item_id']}\n" for i in items), encoding="utf-8")
print(f"{len(items)} parts with figures in the question, the same questions as in v2 -> {out}")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1

step() {
  local label=$1 attempt
  shift
  for attempt in 1 2 3; do  # a step that stops with an error, as one did in v1 when the connection was lost
    sleep 60  # so that the previous step's requests have left the server's one-minute window
    echo "=== $label ($(date '+%H:%M'))"
    uv run python pipeline.py --results $A "$@" 2>&1 | stamp
    (( ${pipestatus[1]} == 0 )) && return
    echo "=== $label stopped with an error (attempt $attempt of 3)"
    sleep 240
  done
}

{
  echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT"
  for pass in 1 2; do  # the second pass tries again what failed in the first, for both runs alike
    step "pass $pass: answers without the figures" solve $D --models $MODELS --runs 2 --parallel 32 --rate 13 \
      --max-tokens 48000 --time-limit 590 $COMMON
  done
  for try in 1 2; do  # the second try grades again what failed in the first
    step "grading try $try: DeepSeek with figures" grade $D --model $DEEPSEEK --images --parallel 16 --rate 13 $COMMON
  done
  uv run python pipeline.py --results $A report $D $COMMON 2>&1 | stamp
  echo "=== finished $(date '+%Y-%m-%d %H:%M')"
} >> $LOG 2>&1 &
echo "Running; follow it with:  tail -f $LOG"
wait
echo "Finished."
