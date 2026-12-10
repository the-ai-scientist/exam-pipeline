#!/bin/zsh
# Harness 1 on the whole benchmark, night of 14 to 15 Nov 2026: every model answers every part with the continuation
# tool (one continuation in mode conclude), and before and after are measured on the same answers. The first request
# of each answer runs under v2's conditions (v2's dataset, prompt, figures, 48,000 tokens and time limits: 590 s for
# Kimi K2.7 and on RCP, 290 s for Gemma 4 31B and Apertus v1.5 70B, which CSCS ends after five minutes). "Before" is
# that first request graded on its own, "after" the answer once continued, so both come from the same sample, server
# load and grader; the run on 12 Nov (runs/2026-11-12_harness_cutoffs.sh) asked again only v2's cut-off answers, which
# gave them a second try that fast answers never had, at another time of day than v2 (docs/results/continuation.md).
#
# Models: the three that the next harnesses are evaluated on, Gemma 4 31B, Apertus v1.5 70B and Qwen 3.6 35B, in both
# runs (this is also their baseline with harness 1 switched on), and Kimi K2.7, GLM-5.3 Flash and DeepSeek V4.1 Flash
# (under its name DeepSeek-V4.1-Flash-1017) in run 1, where the tool matters most. Unlike 12 Nov, RCP has 590 s, so
# that its first request is v2's. Four streams at once, 12 requests per minute in all (the server allows 15 per key):
# Gemma and Apertus (CSCS, 8 open requests, 5 per minute), Qwen (RCP, 16 open, 3), GLM then DeepSeek (RCP, 12 open,
# 2) and Kimi (CSCS, 12 open, 2). For the slow models the number of open requests limits the pace more than the rate:
# with 8 open requests, as in the first start at 22:05, Qwen's 5 to 6 minutes per answer made the RCP stream about 15
# hours long, so it was stopped at 22:15 and started again with these settings. Each stream makes
# four passes, the later ones taking up what failed; then, still in its own stream, it writes the "before" file of
# every answer that needed a continuation (request 1 alone, into results/harness-1/rerun-request1/) and has
# DeepSeek-V4.1-Flash-1017, shown the figures, grade the answers and the "before" files of its models. Answers that
# finished in request 1 are the same before and after and are graded once. The reports come last.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-14_harness1_rerun.sh
# Dry run with the fake models:       FAKE=1 zsh runs/2026-11-14_harness1_rerun.sh
# Follow it with:                     tail -f results/harness-1/rerun/logs/night.log
# Keep the Mac on its charger with the lid open and on the same network. Ctrl-C or closing the window stops it; what is
# written is kept, and running it again continues where it stopped.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
D=problemdb/data
H=results/harness-1/rerun
B=results/harness-1/rerun-request1
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v2
PROMPT=2026-10-23.1
GEMMA=CSCS-Inference/google/gemma-4-31B-it
APERTUS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B
QWEN=RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code
GLM=RCP-AIaaS/zai-org/GLM-5.3-Flash
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
GRADER=$DEEPSEEK
FAKE_FLAG=()
PAUSE=120
if [[ -n ${FAKE:-} ]]; then  # the same steps with the fake models, in folders of their own, without pauses
  H=results/harness-1/rerun-fake B=results/harness-1/rerun-request1-fake FAKE_FLAG=(--fake) PAUSE=0
  GEMMA=fake/gemma APERTUS=fake/apertus QWEN=fake/qwen KIMI=fake/slow GLM=fake/glm DEEPSEEK=fake/deepseek
  GRADER=fake/grader
fi
LOG=$H/logs/night.log
HARNESS=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude)
mkdir -p $H/logs $B

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

uv run python - $DATASET $PROMPT <<'EOF' 2>&1 | stamp | tee -a $LOG
import sys
import exams, prompts
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != tuple(sys.argv[1:]):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not those of v2; "
             "nothing was sent.")
print("dataset and prompt of v2")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1

pipeline() { uv run python pipeline.py $FAKE_FLAG --timeout 660 "$@" 2>&1 | stamp; }

solve() {  # model, run, time limit, open requests, requests per minute
  echo "=== solve $1 run $2 ($(date '+%H:%M'))"
  pipeline --results $H solve $D --models $1 --run $2 --time-limit $3 --parallel $4 --rate $5 $HARNESS
}

request1() {  # the "before" file of every answer of these models that needed a continuation: request 1 alone
  uv run python - $H $B "$@" <<'EOF' 2>&1 | stamp
import glob, json, sys
from pathlib import Path
from common import strip_thinking, write_json

source, target, *models = sys.argv[1:]
LATER = ("first_finish_reason", "continuations", "continue_mode", "continue_prompt_version", "rounds")
written = 0
for path in sorted(glob.glob(f"{source}/*/answers/*/run*/*.json")):
    if path.endswith(".partial.json"):
        continue
    a = json.loads(Path(path).read_text(encoding="utf-8"))
    out = Path(target) / Path(path).relative_to(source)
    if a["model"] not in models or a.get("first_finish_reason") != "time" or out.exists():
        continue
    first = a["rounds"][0]
    before = {k: v for k, v in a.items() if k not in LATER}
    before.update({"seconds": first["seconds"], "finish_reason": first["finish_reason"], "usage": first["usage"],
                   "answer": strip_thinking(first["raw_reply"]), "raw_reply": first["raw_reply"]})
    out.parent.mkdir(parents=True, exist_ok=True)
    write_json(out, before)
    written += 1
print(f"{written} new answers of request 1 alone in {target}, for {', '.join(m.split('/')[-1] for m in models)}")
EOF
}

grade() {  # requests per minute, then the models whose answers to grade, both sides, two tries each
  local rate=$1; shift
  local solvers=${(j:,:)@}
  for folder in $H $B; do
    for try in 1 2; do
      echo "=== grade $folder, $solvers, try $try ($(date '+%H:%M'))"
      pipeline --results $folder grade $D --model $GRADER --solvers $solvers --allow-draft --images \
        --parallel 16 --rate $rate | grep -v "^[0-9:]* \(RCP\|CSCS\|fake\)"
    done
  done
}

cscs() {
  for pass in 1 2 3 4; do
    echo "=== cscs: pass $pass"
    for run in 1 2; do solve $GEMMA $run 290 8 5; solve $APERTUS $run 290 8 5; done
    sleep $PAUSE
  done
  request1 $GEMMA $APERTUS
  grade 5 $GEMMA $APERTUS
}

qwen() {
  for pass in 1 2 3 4; do
    echo "=== qwen: pass $pass"
    for run in 1 2; do solve $QWEN $run 590 16 3; done
    sleep $PAUSE
  done
  request1 $QWEN
  grade 3 $QWEN
}

rcp() {
  for pass in 1 2 3 4; do
    echo "=== rcp: pass $pass"
    solve $GLM 1 590 12 2
    solve $DEEPSEEK 1 590 12 2
    sleep $PAUSE
  done
  request1 $GLM $DEEPSEEK
  grade 2 $GLM $DEEPSEEK
}

kimi() {
  for pass in 1 2 3 4; do
    echo "=== kimi: pass $pass"
    solve $KIMI 1 590 12 2
    sleep $PAUSE
  done
  request1 $KIMI
  grade 2 $KIMI
}

{
  echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT"
  cscs > >(sed -u 's/^/[cscs] /') &
  qwen > >(sed -u 's/^/[qwen] /') &
  rcp > >(sed -u 's/^/[rcp] /') &
  kimi > >(sed -u 's/^/[kimi] /') &
  wait
  for folder in $H $B; do
    uv run python pipeline.py $FAKE_FLAG --results $folder report $D --allow-draft 2>&1 | tail -20 | stamp
  done
  echo "=== finished $(date '+%Y-%m-%d %H:%M')"
} >> $LOG 2>&1 &
echo "Running; follow it with:  tail -f $LOG"
wait
echo "Finished."
