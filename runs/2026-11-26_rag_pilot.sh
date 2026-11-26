#!/bin/zsh
# RAG pilot, 26 Nov 2026: do excerpts of students' summaries help the models on the two Baustatik exams?
#
# The four models of v3 answer the 35 parts of Baustatik I (HS 2022) and Baustatik II (FS 2026) with one continuation
# (bare+continue) and with the same plus the excerpts that retrieval.py found for each part in the summaries of
# rag-corpus/manifest.csv (bare+continue+rag-summaries, 5 excerpts, at most 2 per file). Both arms run at the same
# time, each server's models in a pair of streams, so that the servers' load is the same for both; Gemma and Apertus
# have streams of their own so that Gemma's sampling setting (GEMMA_SAMPLING) does not reach Apertus. Otherwise as in
# v3: the question's figures, 48,000 tokens, 590 seconds on RCP and 290 on CSCS. RUNS runs (default 3), two passes
# each so that the second takes up what the first left failed; then DeepSeek-V4.1-Flash-1017, shown the figures,
# grades every answer, report makes one report per arm, and runs/2026-11-26_rag_pilot_compare.py compares them.
# The excerpts used are copied into the results folder first, so that a later retrieval cannot change them.
# About 840 answers for 3 runs: some 2 to 3 hours of answers, then about 1.5 hours of grading.
#
# Start it from the repository with:  caffeinate -is zsh runs/2026-11-26_rag_pilot.sh
# Dry run with the fake models:       FAKE=1 zsh runs/2026-11-26_rag_pilot.sh
# Follow it with:                     tail -f results/rag-pilot/logs/pilot.log
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
R=results/rag-pilot
RUNS=${RUNS:-3}
EXAMS=(problemdb/data/baustatik-i problemdb/data/baustatik-ii)
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GEMMA=CSCS-Inference/google/gemma-4-31B-it
APERTUS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
GEMMA_SAMPLING=()  # Gemma's sampling options, set from the result of runs/2026-11-26_gemma_sampling_pilot.sh
FAKE_FLAG=()
if [[ -n ${FAKE:-} ]]; then  # the same steps with fake models, in a folder of their own
  R=results/rag-pilot-fake RCP=fake/deepseek,fake/qwen GEMMA=fake/gemma APERTUS=fake/apertus GRADER=fake/grader
  FAKE_FLAG=(--fake)
fi
PASSAGES=$R/passages.json
BASE=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude --runs $RUNS --rate 2)
mkdir -p $R/logs
LOG=$R/logs/pilot.log

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi
[[ -f $PASSAGES ]] || cp results/rag/rag-summaries/passages.json $PASSAGES || exit 1
echo "code $(git rev-parse --short HEAD), excerpts $(shasum -a 256 $PASSAGES | cut -c1-12), runs $RUNS, started" \
  "$(date '+%Y-%m-%d %H:%M')" | tee -a $LOG

solve() {  # stream name, models, time limit, open requests, then options of the arm
  local name=$1 models=$2 limit=$3 open=$4
  shift 4
  for pass in 1 2; do
    echo "== $name pass $pass $(date '+%H:%M')"
    uv run python pipeline.py $FAKE_FLAG --timeout 660 --results $R solve $EXAMS --models $models $BASE \
      --time-limit $limit --parallel $open "$@"
  done > $R/logs/solve-$name.log 2>&1
}
solve rcp-base $RCP 590 8 &
solve rcp-rag $RCP 590 8 --rag $PASSAGES &
solve gemma-base $GEMMA 290 4 $GEMMA_SAMPLING &
solve gemma-rag $GEMMA 290 4 $GEMMA_SAMPLING --rag $PASSAGES &
solve apertus-base $APERTUS 290 4 &
solve apertus-rag $APERTUS 290 4 --rag $PASSAGES &
wait
echo "answered $(date '+%H:%M')" | tee -a $LOG
grep -h "answered, " $R/logs/solve-*.log | tee -a $LOG

uv run python pipeline.py $FAKE_FLAG --results $R grade $EXAMS --allow-draft --images --model $GRADER --parallel 12 \
  --rate 13 > $R/logs/grade.log 2>&1
echo "graded $(date '+%H:%M')" | tee -a $LOG
grep -h "graded, " $R/logs/grade.log | tee -a $LOG
for arm in "" "--rag $PASSAGES"; do
  uv run python pipeline.py $FAKE_FLAG --results $R report $EXAMS --allow-draft --continuations 1 ${=arm} \
    >> $R/logs/report.log 2>&1
done
uv run python runs/2026-11-26_rag_pilot_compare.py $R 2>&1 | tee -a $LOG
