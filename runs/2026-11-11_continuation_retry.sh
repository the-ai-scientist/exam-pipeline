#!/bin/zsh
# Follow-up of runs/2026-11-11_continuation_pilot.sh. On the evening of 11 Nov the server ended many open requests at
# the same moment, both on CSCS (Kimi, 20:40:27, 20:45:30) and on RCP (GLM, 20:47:17), after 1 to 10 minutes of
# reasoning and without a finish reason, so many of the pilot's answers failed. This script waits until the pilot
# has stopped, then takes up what is missing in up to four more passes, five minutes apart, with fewer requests at
# once (4 per Kimi variant, 8 in all as in v2, and 4 on RCP), and stops early once every answer is there. Then it
# grades and reports again. Parts, prompt, limits and continuation modes are the pilot's; only the number of requests
# at the same time is lower. Continuations that failed are taken up from their partial files.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-11_continuation_retry.sh
# Follow it with:                     tail -f results/harness-1/pilot/logs/retry.log
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
D=problemdb/data
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code
GLM=RCP-AIaaS/zai-org/GLM-5.3-Flash
DEEPSEEK=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash
P=results/harness-1/pilot
LOG=$P/logs/retry.log
COMMON=(--allow-draft --images --max-tokens 48000)

stamp() {
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

missing() {  # answers still to come: 15 per Kimi variant, the GLM and DeepSeek parts once each
  local want=$(( 2 * $(wc -l < $P/parts-kimi.txt) + $(wc -l < $P/parts-glm.txt) + $(wc -l < $P/parts-deepseek.txt) ))
  local files=($P/{think,conclude,no-limit}/*/answers/*/run1/*.json(N))  # (N): an empty list if none yet
  local answers=(${files:#*.partial.json})  # without the partial files of continuations still to come
  echo $(( want - ${#answers} ))
}

solve() {
  local label=$1 results=$2
  shift 2
  echo "=== $label ($(date '+%H:%M'))"
  uv run python pipeline.py --timeout 660 --results $results solve $D "$@" $COMMON 2>&1 | stamp
}

{
  while pgrep -f "continuation_pilot.sh" > /dev/null; do sleep 60; done
  echo "=== retry started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD), $(missing) answers missing"
  for pass in 1 2 3 4; do
    (( $(missing) == 0 )) && break
    sleep 300  # let the server settle and the last requests leave its one-minute window
    solve "retry $pass: Kimi, think" $P/think --models $KIMI --items $P/parts-kimi.txt --time-limit 590 \
      --continuations 1 --continue-mode think --parallel 4 --rate 2 &
    solve "retry $pass: Kimi, conclude" $P/conclude --models $KIMI --items $P/parts-kimi.txt --time-limit 590 \
      --continuations 1 --continue-mode conclude --parallel 4 --rate 2 &
    { solve "retry $pass: GLM" $P/no-limit --models $GLM --items $P/parts-glm.txt --parallel 4 --rate 4
      solve "retry $pass: DeepSeek" $P/no-limit --models $DEEPSEEK --items $P/parts-deepseek.txt --parallel 4 --rate 4
    } &
    wait
    echo "=== after retry $pass: $(missing) answers missing"
  done
  for folder in think conclude no-limit; do
    parts=$P/parts-kimi.txt
    [[ $folder == no-limit ]] && parts=$P/parts-rcp.txt
    for try in 1 2; do
      sleep 60
      echo "=== grading try $try: $folder ($(date '+%H:%M'))"
      uv run python pipeline.py --timeout 660 --results $P/$folder grade $D --model $DEEPSEEK --items $parts \
        --allow-draft --images --parallel 16 --rate 13 2>&1 | stamp
    done
    uv run python pipeline.py --results $P/$folder report $D --items $parts --allow-draft 2>&1 | stamp
  done
  echo "=== retry finished $(date '+%Y-%m-%d %H:%M'), $(missing) answers missing"
} >> $LOG 2>&1 &
echo "Waiting for the pilot to stop; follow it with:  tail -f $LOG"
wait
echo "Finished."
