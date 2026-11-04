#!/bin/zsh
# Run 2 of baseline v2, graded by DeepSeek V4.1 Flash shown the figures: the grader chosen on 4 November for both
# runs, since it is as close to the other graders as Kimi K2.7 with figures, left 1 answer of run 1 ungraded instead
# of 7, and took a median of 14 s per grade instead of 36 s. Its grades of run 1 are already in results/v2.
# Two tries, the second grading again what failed in the first, then the report, which then holds both runs.
# Expected about three hours at 13 requests per minute: the server allows 15, and nothing else is running.
# Ctrl-C or closing the window stops it; running it again continues where it stopped. Keep the Mac on its charger
# with the lid open and on the same network, since requests hang on a dead connection after a network change.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP  # the requests run in the background, which Ctrl-C alone misses
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1  # write each log line at once, not in blocks
D=problemdb/data
V=results/v2
LOG=$V/logs/run2_deepseek.log
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v2
PROMPT=2026-10-23.1
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash

if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {  # each line with the time it was written, so that failures can be dated
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

uv run python - $DATASET $PROMPT <<'EOF' 2>&1 | stamp | tee -a $LOG
import sys
import exams, prompts

dataset, prompt = sys.argv[1:]
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != (dataset, prompt):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not {dataset} and "
             f"{prompt} as in v2; nothing was sent.")
print("dataset and prompt of v2")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1

echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT" >> $LOG
for try in 1 2; do  # the second try grades again what failed in the first
  echo "=== run 2 graded by DeepSeek with figures, try $try" >> $LOG
  uv run python pipeline.py --results $V grade $D --model $DEEPSEEK --images --run 2 --allow-draft \
    --parallel 16 --rate 13 2>&1 | stamp >> $LOG
done
uv run python pipeline.py --results $V report $D --allow-draft 2>&1 | stamp >> $LOG
echo "=== finished $(date '+%Y-%m-%d %H:%M')" >> $LOG
