#!/bin/zsh
# Early grading for runs/2026-11-27_rag_full.sh, 27 Nov 2026: grades the answers of Gemma and Apertus as soon as their
# four streams have finished, while DeepSeek and Qwen are still answering on RCP, so that the main script's grading,
# which starts once every stream is done, only has the RCP answers left. About 7 hours sooner at the end.
#
# The grades are the same as the main script's: same grader, prompt and settings, and each grade depends only on its
# answer file, which solve writes whole (through a temporary file) and never changes afterwards; the main script's
# grading skips the answers graded here. The grader runs on RCP, which is still answering for DeepSeek and Qwen, so it
# is kept gentle (8 requests per minute, 6 at a time): with the RCP streams' 2 + 2 per minute the key stays under its
# 15. Any slowdown it causes on RCP falls on both arms alike, since they run at the same time.
#
# Start it next to the main script, detached:
#   nohup zsh runs/2026-11-27_rag_full_early_grade.sh > results/rag-full.early-grade.nohup.log 2>&1 &
set -u
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
R=results/rag-full
LOG=$R/logs/run.log
EXAMS=(problemdb/data/{baustatik-i,baustatik-ii,geodaetische-messtechnik,geologie-und-petrographie,grundbau,hydraulik}
       problemdb/data/{hydrology,stahlbeton-i-ii,verkehrsplanung-verkehr-i,wasserbau})
SOLVERS=CSCS-Inference/google/gemma-4-31B-it,CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017

# Only the lines written after this script starts count, since the log keeps those of earlier starts (28 Nov: runs 4
# and 5 were added with RUNS=5). Started after the main script; it gives up if the main script is no longer running.
START=$(wc -l < $LOG)
until (( $(tail -n +$((START + 1)) $LOG | grep -cE '^(gemma|apertus)-(base|rag) answered') >= 4 )); do
  pgrep -f 'runs/2026-11-27_rag_full.sh' > /dev/null || { echo "the main script is not running"; exit 1; }
  sleep 300
done
echo "early grading of Gemma and Apertus started $(date '+%H:%M')" | tee -a $LOG
uv run python pipeline.py --results $R grade $EXAMS --allow-draft --images --model $GRADER --solvers $SOLVERS \
  --parallel 6 --rate 8 >> $R/logs/grade-early.log 2>&1
echo "early grading done $(date '+%H:%M'): $(grep -h 'graded, ' $R/logs/grade-early.log | tail -1)" | tee -a $LOG
