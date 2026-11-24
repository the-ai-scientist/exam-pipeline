#!/bin/zsh
# The correct strategy (a proposer answers, a corrector checks and hands in the corrected answer) with concise, on the
# ten civil engineering exams of baseline v3, two runs, to compare with v3's two concise runs part by part. Settings
# as in runs/2026-11-23_v3_concise.sh: the four models, 590 s on RCP and 290 s on CSCS per agent, 48,000 tokens, half
# the key's 15 requests per minute for each server, DeepSeek V4.1 Flash grading with the figures. Each solve runs three
# times: the later passes answer again only what failed, such as a reply RCP cut off, which it did 18 times in one
# pass of v3. Grading follows once both servers are done. Keep the Mac open and plugged in: a closed lid stalls it.
#     nohup caffeinate -dims zsh runs/2026-11-24_v3_correct.sh > results/v3/correct.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
R=results/v3; RUNS=${RUNS:-2}
EXAMS=(${(f)"$(ls -d problemdb/data/*/ | grep -v physik-bauing)"})
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
CSCS=CSCS-Inference/google/gemma-4-31B-it,CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
BASE=(--allow-draft --images --max-tokens 48000 --rate 7 --harness correct --concise --runs $RUNS)
mkdir -p $R

solve() {  # models, time limit, answers at once
  for pass in 1 2 3; do
    echo "== pass $pass $(date)"
    uv run python pipeline.py --results $R solve "${EXAMS[@]}" --models $1 "${BASE[@]}" --time-limit $2 --parallel $3
  done
}
solve $RCP 590 16 > $R/correct-solve-rcp.log 2>&1 &
solve $CSCS 290 6 > $R/correct-solve-cscs.log 2>&1 &
wait
echo "solved $(date)"

uv run python pipeline.py --results $R grade "${EXAMS[@]}" --model $GRADER --allow-draft --images --parallel 12 \
  --rate 13 > $R/correct-grade.log 2>&1
uv run python pipeline.py --results $R report "${EXAMS[@]}" --allow-draft --harness correct --concise \
  > $R/correct-report.log 2>&1
echo "all done $(date)"
