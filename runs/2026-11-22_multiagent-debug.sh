#!/bin/zsh
# The multi-agent strategies, correct and judge, with concise and without the sandbox, on the three debug parts:
# one run each, for the four models. RCP and CSCS run side by side, each with half the key's 15 requests per minute.
# Launch it so that it survives closing the terminal and keeps the Mac awake while it runs:
#     nohup caffeinate -dims zsh runs/2026-11-22_multiagent-debug.sh > results/debug/multi.log 2>&1 &
cd "$(dirname "$0")/.." || exit 1
D=problemdb/data; R=results/debug
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
CSCS=CSCS-Inference/google/gemma-4-31B-it,CSCS-Inference/swiss-ai/Apertus-v1.5-70B
BASE=(--allow-draft --items $R/items.txt --images --max-tokens 48000 --parallel 6 --rate 7 --concise)

(uv run python pipeline.py --results $R solve $D --models $RCP "${BASE[@]}" --time-limit 590 --harness correct &&
 uv run python pipeline.py --results $R solve $D --models $RCP "${BASE[@]}" --time-limit 590 --harness judge) \
  > $R/multi-rcp.log 2>&1 &
(uv run python pipeline.py --results $R solve $D --models $CSCS "${BASE[@]}" --time-limit 290 --harness correct &&
 uv run python pipeline.py --results $R solve $D --models $CSCS "${BASE[@]}" --time-limit 290 --harness judge) \
  > $R/multi-cscs.log 2>&1 &
wait
echo "all done"
