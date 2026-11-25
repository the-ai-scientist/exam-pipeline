#!/bin/zsh
# Kimi K2.7's continuation in mode conclude again, now within the same 590 s as its first request. In the pilot of
# 11 Nov (runs/2026-11-11_continuation_pilot.sh) the continuation had at most 300 s, and 8 of its 12 answers were cut
# off there while Kimi was still writing (56.6% of the points against 93.7% for the 4 that ended by themselves).
# Same 15 parts (results/harness-1/pilot/parts-kimi.txt), same settings otherwise: one run, --images, 48,000
# tokens, 8 requests at a time and 2 per minute as in v2. Graded by DeepSeek-V4.1-Flash-1017 shown the figures, the
# name under which the server lists DeepSeek V4.1 Flash since 11 Nov (runs/2026-11-12_grader_1017_check.py).
# Two passes, the second taking up what failed in the first. Expected about one to one and a half hours.
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-12_conclude_590.sh
# Follow it with:                     tail -f results/harness-1/pilot/logs/conclude_590.log
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
D=problemdb/data
P=results/harness-1/pilot
KIMI=CSCS-Inference/moonshotai/Kimi-K2.7-Code
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
LOG=$P/logs/conclude_590.log
PARTS=$P/parts-kimi.txt

if [[ -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi

stamp() {
  while IFS= read -r line; do print -r -- "$(date '+%H:%M:%S') $line"; done
}

{
  echo "=== started $(date '+%Y-%m-%d %H:%M'), code $(git rev-parse HEAD)"
  for pass in 1 2; do
    echo "=== pass $pass: Kimi, continuation conclude within 590 s ($(date '+%H:%M'))"
    uv run python pipeline.py --timeout 660 --results $P/conclude-590 solve $D --models $KIMI --items $PARTS \
      --allow-draft --images --max-tokens 48000 --time-limit 590 --continuations 1 --continue-mode conclude \
      --parallel 8 --rate 2 2>&1 | stamp
    sleep 60
  done
  for try in 1 2; do
    echo "=== grading try $try ($(date '+%H:%M'))"
    uv run python pipeline.py --timeout 660 --results $P/conclude-590 grade $D --model $GRADER --items $PARTS \
      --allow-draft --images --parallel 16 --rate 13 2>&1 | stamp
  done
  uv run python pipeline.py --results $P/conclude-590 report $D --items $PARTS --allow-draft 2>&1 | stamp
  uv run python runs/2026-11-11_continuation_parts.py 2>&1 | stamp
  echo "=== finished $(date '+%Y-%m-%d %H:%M')"
} >> $LOG 2>&1 &
echo "Running; follow it with:  tail -f $LOG"
wait
echo "Finished."
