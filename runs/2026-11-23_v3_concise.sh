#!/bin/zsh
# Baseline v3: the four models answer every part of the ten civil engineering exams with the concise harness, one run,
# then DeepSeek V4.1 Flash grades the answers shown the figures, as in v2. The physics exam (physik-bauing) is left out.
# Runs 2 and 3 can follow with RUNS=3: solve skips the answers already saved, so only the new runs are answered.
# RCP and CSCS answer side by side, each with half the key's 15 requests per minute; RCP gets 16 answers at once,
# since its answers take minutes and would otherwise fall short of the rate. Each solve runs twice: the second pass
# answers again only what the first left failed, such as a reply the server cut off. Grading follows once both are done.
# Launch it so that it survives closing the terminal and keeps the Mac awake while it runs:
#     nohup caffeinate -dims zsh runs/2026-11-23_v3_concise.sh > results/v3/run.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
R=results/v3; RUNS=${RUNS:-1}
EXAMS=(${(f)"$(ls -d problemdb/data/*/ | grep -v physik-bauing)"})
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
CSCS=CSCS-Inference/google/gemma-4-31B-it,CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
BASE=(--allow-draft --images --max-tokens 48000 --rate 7 --concise --runs $RUNS)
mkdir -p $R

solve() {  # models, time limit, answers at once
  for pass in 1 2; do
    echo "== pass $pass $(date)"
    uv run python pipeline.py --results $R solve "${EXAMS[@]}" --models $1 "${BASE[@]}" --time-limit $2 --parallel $3
  done
}
solve $RCP 590 16 > $R/solve-rcp.log 2>&1 &
solve $CSCS 290 6 > $R/solve-cscs.log 2>&1 &
wait
echo "solved $(date)"

uv run python pipeline.py --results $R grade "${EXAMS[@]}" --model $GRADER --allow-draft --images --parallel 12 \
  --rate 13 > $R/grade.log 2>&1
uv run python pipeline.py --results $R report "${EXAMS[@]}" --allow-draft --concise > $R/report.log 2>&1
echo "all done $(date)"
