#!/bin/zsh
# Night benchmark of 23 October 2026 on all exams of the question database, drafts included.
# 8 models answer every part; Nemotron grades the answers whose solution has no figure. Run 1 of every model is
# answered, graded and reported first, then run 2 with the time that is left. The Swiss AI server allows 15 requests
# per minute per user and counts refused ones too, so the steps run one after another, each with --rate 13 (one
# request every 4.6 seconds) and after a minute's pause; one run is about 4,000 requests (5 hours). The server also
# ends every request after ten minutes, so the parallel requests rotate through the models, and Qwen 3.5 (397B), which
# took five to seven minutes even for short questions, is left out of this run.
# Start it from the repository with:  caffeinate -is zsh runs/2026-10-23_night.sh
# Follow it with:                     tail -f results/v1/logs/2026-10-23_night.log
# Running it again continues where it stopped. Answers, grades and reports go to results/v1/, which git ignores
# (until 4 November they were at the top of results/).
set -u
cd "${0:A:h}/.."  # the repository, wherever it is
export PYTHONUNBUFFERED=1  # write each log line at once, not in blocks
D=problemdb/data
R=results/v1
LOG=$R/logs/2026-10-23_night.log
mkdir -p ${LOG:h}
G=CSCS-Inference/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16
IMAGE_MODELS=CSCS-Inference/moonshotai/Kimi-K2.7-Code,CSCS-Inference/swiss-ai/Apertus-v1.5-70B,CSCS-Inference/google/gemma-4-31B-it,CSCS-Inference/swiss-ai/Apertus-v1.5-8B,RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash,RCP-AIaaS/zai-org/GLM-5.3-Flash,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
TEXT_MODEL=RCP-AIaaS/openai/gpt-oss-120b  # reads no images, so it answers only the parts without any figure
LIMIT=(--allow-draft --rate 13)

step() {
  sleep 60  # so that the previous step's requests have left the server's one-minute window
  echo "=== $* ($(date '+%H:%M'))"
  uv run python pipeline.py --results $R "$@"
}

echo "started $(date '+%H:%M')" >> $LOG
for runs in 1 2; do
  for pass in 1 2; do  # the second pass tries again what failed in the first
    step solve $D --models $IMAGE_MODELS --images --runs $runs --parallel 32 $LIMIT
    step solve $D --models $TEXT_MODEL --no-figures --runs $runs --parallel 8 $LIMIT
    step grade $D --model $G --parallel 16 $LIMIT
  done
  step report $D --allow-draft --no-solution-figures
  step report $D --allow-draft --no-figures
done >> $LOG 2>&1
echo "finished $(date '+%H:%M')" >> $LOG
