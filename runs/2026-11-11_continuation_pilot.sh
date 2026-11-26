#!/bin/zsh
# The pilot of the first harness tool, November 2026: does continuing an answer cut off at the time limit bring
# back the points that Kimi K2.7, GLM-5.3 Flash and DeepSeek V4.1 Flash lost to empty answers in baseline v2?
#
# CSCS, which runs Kimi, ends every request after ten minutes and keeps nothing, so there the answer is continued in
# a second request given the reasoning of the first (solve --continuations 1), in two variants on the same parts:
# think (go on reasoning, then answer) and conclude (answer at once, without thinking where the server allows it,
# within 300 s; later the same limit as think). RCP, which runs GLM and DeepSeek, has no time limit of its own, and we decided on 11 Nov to drop
# ours there; these two models answer the same kind of parts again with only the 48,000-token limit.
#
# Parts, drawn per model with seed 11 from its v2 answers: 10 parts it left empty at the time limit in both runs and 5
# it left empty in one run (DeepSeek has only 6 of the first kind). One run; everything else as in v2: dataset,
# prompt, --images, 48,000 tokens, 590 s for Kimi, and the grader, DeepSeek shown the figures of the question and the
# solution. The pilot shows how the tool behaves; with 15 parts per model it cannot estimate points. A part may also
# finish in the first request, because the server is less busy than during v2; runs/2026-11-11_continuation_parts.py
# therefore credits the tool only with the answers that were empty after the first request and written after the
# continuation.
#
# Two streams run at the same time, at 11 requests per minute in all (the server allows 15 per key): Kimi's two
# variants side by side, so that both meet the same load on CSCS, and GLM and DeepSeek on RCP. Each stream makes two
# passes, the second taking up again what failed in the first (from the partial files for a failed continuation).
# Expected: Kimi about an hour, RCP about half an hour (up to 18 min per answer at 48,000 tokens), grading 15 min.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-11_continuation_pilot.sh
# Dry run with the fake models:       FAKE=1 zsh runs/2026-11-11_continuation_pilot.sh
# Follow it with:                     tail -f results/harness-1/pilot/logs/pilot.log
# Keep the Mac on its charger with the lid open and on the same network. Ctrl-C or closing the window stops it;
# what is written is kept, and running it again continues where it stopped. Everything goes to
# results/harness-1/pilot/, which git ignores.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP  # the requests run in the background, which Ctrl-C alone misses
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1  # write each log line at once, not in blocks
D=problemdb/data
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset and prompt of v2
PROMPT=2026-10-23.1
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code
GLM=RCP-AIaaS/zai-org/GLM-5.3-Flash
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash
GRADER=$DEEPSEEK
P=results/harness-1/pilot
FAKE_FLAG=()
PAUSE=60  # seconds between steps, so that the previous step's requests have left the server's one-minute window
if [[ -n ${FAKE:-} ]]; then  # the same steps with the fake models, in a folder of their own, without pauses
  P=results/harness-1/pilot-fake
  FAKE_FLAG=(--fake)
  KIMI=fake/slow GLM=fake/glm DEEPSEEK=fake/deepseek GRADER=fake/grader PAUSE=0
fi
LOG=$P/logs/pilot.log
COMMON=(--allow-draft --images)
mkdir -p $P/logs

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {  # each line with the time it was written, so that failures can be dated
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

# Before any request: the dataset and prompt of v2, and the parts of each model, each the same question as in v2.
uv run python - $DATASET $PROMPT $P <<'EOF' 2>&1 | stamp | tee -a $LOG
import glob, json, random, sys
from collections import defaultdict
from pathlib import Path
import exams, prompts

dataset, prompt, out = sys.argv[1:]
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != (dataset, prompt):
    sys.exit(f"The dataset is {exams.dataset_commit()} and the prompt {prompts.PROMPT_VERSION}, not {dataset} and "
             f"{prompt} as in v2; nothing was sent.")
hashes = {(i["exam_id"], i["item_id"]): i["question_hash"] for i in exams.load_items([Path("problemdb/data")], True)}
models = {"kimi": "CSCS-Inference/moonshotai/Kimi-K2.7-Code", "glm": "RCP-AIaaS/zai-org/GLM-5.3-Flash",
          "deepseek": "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash"}
empty = defaultdict(set)  # (model, exam, item) -> the v2 runs that were empty at the time limit
for path in glob.glob("results/v2/*/answers/*-images/run*/*.json"):
    a = json.loads(Path(path).read_text(encoding="utf-8"))
    if a["model"] in models.values() and hashes.get((a["exam_id"], a["item_id"])) == a["question_hash"]:
        empty[a["model"], a["exam_id"], a["item_id"]]  # every answered part, so that one-run parts are counted
        if a["finish_reason"] == "time" and not a["answer"].strip():
            empty[a["model"], a["exam_id"], a["item_id"]].add(a["run"])
rng = random.Random(11)
for name, model in models.items():
    both = sorted(f"{e}/{i}" for (m, e, i), runs in empty.items() if m == model and len(runs) == 2)
    one = sorted(f"{e}/{i}" for (m, e, i), runs in empty.items() if m == model and len(runs) == 1)
    parts = rng.sample(both, min(10, len(both))) + rng.sample(one, min(5, len(one)))
    Path(out, f"parts-{name}.txt").write_text("".join(f"{p}\n" for p in parts), encoding="utf-8")
    print(f"{name}: {len(parts)} parts ({min(10, len(both))} of {len(both)} empty in both v2 runs, "
          f"{min(5, len(one))} of {len(one)} in one) -> {out}/parts-{name}.txt")
EOF
(( ${pipestatus[1]} == 0 )) || exit 1
cat $P/parts-glm.txt $P/parts-deepseek.txt | sort -u > $P/parts-rcp.txt

step() {  # one pipeline command into a results folder, tried up to three times if it stops with an error
  local label=$1 results=$2 attempt
  shift 2
  for attempt in 1 2 3; do
    sleep $PAUSE
    echo "=== $label ($(date '+%H:%M'))"
    uv run python pipeline.py $FAKE_FLAG --timeout 660 --results $results "$@" 2>&1 | stamp
    (( ${pipestatus[1]} == 0 )) && return
    echo "=== $label stopped with an error (attempt $attempt of 3)"
    sleep $(( PAUSE * 4 ))
  done
}

kimi() {  # mode: think or conclude
  local mode=$1 pass
  for pass in 1 2; do
    step "pass $pass: Kimi, continuation $mode" $P/$mode solve $D --models $KIMI --items $P/parts-kimi.txt $COMMON \
      --max-tokens 48000 --time-limit 590 --continuations 1 --continue-mode $mode --parallel 8 --rate 2
  done
}

rcp() {
  local pass
  for pass in 1 2; do
    step "pass $pass: GLM without a time limit" $P/no-limit solve $D --models $GLM --items $P/parts-glm.txt $COMMON \
      --max-tokens 48000 --parallel 8 --rate 4
    step "pass $pass: DeepSeek without a time limit" $P/no-limit solve $D --models $DEEPSEEK \
      --items $P/parts-deepseek.txt $COMMON --max-tokens 48000 --parallel 8 --rate 4
  done
}

{
  echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), dataset $DATASET, prompt $PROMPT"
  kimi think &
  kimi conclude &
  rcp &
  wait
  for folder in think conclude no-limit; do
    parts=$P/parts-kimi.txt
    [[ $folder == no-limit ]] && parts=$P/parts-rcp.txt
    for try in 1 2; do  # the second try grades again what failed in the first
      step "grading try $try: $folder, DeepSeek with figures" $P/$folder grade $D --model $GRADER --items $parts \
        $COMMON --parallel 16 --rate 13
    done
    uv run python pipeline.py $FAKE_FLAG --results $P/$folder report $D --items $parts --allow-draft 2>&1 | stamp
  done
  echo "=== finished $(date '+%Y-%m-%d %H:%M')"
} >> $LOG 2>&1 &
echo "Running; follow it with:  tail -f $LOG"
wait
echo "Finished."
