#!/bin/zsh
# The grader panel on run 1 of baseline v2: six graders grade the same answers, so that they can be compared with
# each other and, on a sample, with hand grading. It waits until runs/2026-11-02_v2.sh has finished, since both use
# the server's 15 requests per minute.
# Each grader first grades the five planted answers to the invented exam (examples/SYNTHETIC.md), whose correct
# scores are known, in results/grader_preflight/; a grader that grades fewer than four of them is left out. Then two
# streams grade run 1 of v2 in results/v2/, next to the answers:
#   fast, 9 requests per minute: Nemotron, the grader of v1; Nemotron again on a copy of the answers in
#     results/v2_retest/, which shows how much its grades vary on their own; gpt-oss-120b, DeepSeek V4.1 Flash and
#     Qwen 3.6 on the text; then DeepSeek and Qwen again with the figures of the question and of the solution;
#   slow, 4 requests per minute: GLM-5.3 on a sample of 55 parts, drawn once with seed 0 and kept in
#     results/v2/samples/, since it takes about three minutes per grade; Kimi K2.7 on the text, then with the figures.
# Without figures a grader leaves out the parts whose solution has figures. Empty answers get 0 without a request.
# Each pass is made twice, the second time trying again what failed, and a step that stops with an error is started
# again. Expected duration: about 20 hours after v2 has finished, so it can be stopped and started again.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-02_graders.sh
# Follow it with:                     tail -f results/v2/logs/graders*.log
# Ctrl-C or closing the window stops it. Grades already written are kept, and running the script again continues
# where it stopped. Keep the Mac on its charger with the lid open.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP  # the requests run in the background, which Ctrl-C alone misses
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1  # write each log line at once, not in blocks
D=problemdb/data
V=results/v2
R=results/v2_retest
P=results/grader_preflight
SAMPLE=$V/samples/glm-5.3.txt
mkdir -p $V/logs
LOG=$V/logs/graders.log
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v2
PROMPT=2026-10-23.1
NEMOTRON=CSCS-Inference/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16
GPT_OSS=RCP-AIaaS/openai/gpt-oss-120b
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash
QWEN=RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GLM=CSCS-Inference/zai-org/GLM-5.3
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code

if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {  # each line with the time it was written, so that failures can be dated
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

echo "Waiting for baseline v2 to finish ($(date '+%H:%M')); follow it with:  tail -f $LOG" | tee -a $LOG
while pgrep -f 'runs/2026-11-02_v2.sh' > /dev/null; do sleep 60; done
for f in $V/logs/main.log $V/logs/kimi.log; do
  if [[ $(tail -1 $f) != "=== finished"* ]]; then
    echo "Baseline v2 stopped before the end of $f; nothing was graded." | tee -a $LOG
    exit 1
  fi
done
echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT" >> $LOG

# The dataset and prompt of v2, and the sample for GLM-5.3: about one part in five of those without solution figures,
# with the same chance for every part, spread over the exams and over the parts with and without figures.
uv run python - $DATASET $PROMPT $SAMPLE $D <<'EOF' 2>&1 | stamp >> $LOG
import random, sys
from pathlib import Path
import exams, prompts

dataset, prompt, sample, data = sys.argv[1:]
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != (dataset, prompt):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not {dataset} and "
             f"{prompt} as in v2; nothing was sent.")
sample = Path(sample)
if sample.exists():
    print(f"GLM-5.3 sample: {len(sample.read_text().split())} parts, drawn before")
    sys.exit()
items = [i for i in exams.load_items([Path(data)], True) if not i["grading"]["solution_figures"]]
rng = random.Random(0)
rng.shuffle(items)
items.sort(key=lambda i: (i["exam_id"], bool(i["question"]["figures"])))  # stable, so random within each group
n = min(55, len(items))
step = len(items) / n
start = rng.random() * step
chosen = [items[int(start + k * step)] for k in range(n)]  # every step-th part from a random start
sample.parent.mkdir(parents=True, exist_ok=True)
sample.write_text("".join(f"{i['exam_id']}/{i['item_id']}\n" for i in chosen))
print(f"GLM-5.3 sample: {len(chosen)} of the {len(items)} parts without solution figures, seed 0")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1

# The pre-flight, with the whole rate since nothing else runs yet
typeset -A READY
mkdir -p $P/synthetic-ml_2026_hs/answers
cp -Rn examples/planted_answers/ $P/synthetic-ml_2026_hs/answers/
OUT=$(mktemp)
for grader in $NEMOTRON $GPT_OSS $DEEPSEEK $QWEN $GLM $KIMI; do
  echo "=== pre-flight: $grader ($(date '+%H:%M'))" >> $LOG
  uv run python pipeline.py --results $P grade examples/synthetic-ml/2026_hs --model $grader --parallel 5 --rate 13 \
    2>&1 | tee $OUT | stamp >> $LOG
  graded=$(sed -nE 's/^([0-9]+) graded, ([0-9]+) already there.*/\1+\2/p' $OUT)
  if (( ${graded:-0} >= 4 )); then
    READY[$grader]=1
  else
    echo "=== $grader graded fewer than 4 of the 5 planted answers; its passes are left out" >> $LOG
  fi
done
rm -f $OUT
uv run python pipeline.py --results $P report examples/synthetic-ml/2026_hs 2>&1 | stamp >> $LOG

# A copy of run 1's answers for Nemotron's second grading
for f in $V/*/answers/*/run1/*.json; do
  t=$R/${f#$V/}
  [[ -e $t ]] || { mkdir -p ${t:h}; cp $f $t; }
done

step() {
  local label=$1 attempt
  shift
  for attempt in 1 2 3; do  # a step that stops with an error, as one did in v1 when the connection was lost
    sleep 60  # so that the previous step's requests have left the server's one-minute window
    echo "=== $label ($(date '+%H:%M'))"
    uv run python pipeline.py "$@" 2>&1 | stamp
    (( ${pipestatus[1]} == 0 )) && return
    echo "=== $label stopped with an error (attempt $attempt of 3)"
    sleep 240
  done
}

pass() {  # a label, the results folder, the grader and grade's other arguments
  local label=$1 results=$2 grader=$3 try
  shift 3
  if (( ! ${+READY[$grader]} )); then
    echo "=== $label: left out after the pre-flight"
    return
  fi
  for try in 1 2; do  # the second try grades again what failed in the first
    step "$label, try $try" --results $results grade $D --model $grader --run 1 --allow-draft "$@"
  done
}

fast_stream() {
  local fast=(--parallel 16 --rate 9)
  pass "Nemotron" $V $NEMOTRON $fast
  pass "Nemotron, second grading" $R $NEMOTRON $fast
  pass "gpt-oss" $V $GPT_OSS $fast
  pass "DeepSeek" $V $DEEPSEEK $fast
  pass "Qwen" $V $QWEN $fast
  pass "DeepSeek with figures" $V $DEEPSEEK --images $fast
  pass "Qwen with figures" $V $QWEN --images $fast
}

slow_stream() {
  local slow=(--parallel 8 --rate 4)
  pass "GLM-5.3 on the sample" $V $GLM --items $SAMPLE $slow
  pass "Kimi" $V $KIMI $slow
  pass "Kimi with figures" $V $KIMI --images $slow
}

echo "=== graders: ${(k)READY}" >> $LOG
fast_stream >> $V/logs/graders_fast.log 2>&1 &
slow_stream >> $V/logs/graders_slow.log 2>&1 &
wait
uv run python pipeline.py --results $V report $D --allow-draft 2>&1 | stamp >> $LOG
uv run python pipeline.py --results $V report $D --allow-draft --no-solution-figures 2>&1 | stamp >> $LOG
uv run python pipeline.py --results $R report $D --allow-draft --no-solution-figures 2>&1 | stamp >> $LOG
echo "=== finished $(date '+%H:%M')" >> $LOG
echo "Finished."
