#!/bin/zsh
# RAG on the full bench, 27 Nov 2026: do excerpts of the courses' material help the models on the ten exams of v3?
#
# The four models of v3 answer the 241 parts of the ten civil engineering exams (physics left out) with one
# continuation (bare+continue) and with the same plus five excerpts of their course's material (bare+continue+rag-courses):
# the corpus of runs/2026-11-27_rag_corpus.py, retrieved by retrieval.py with at most 2 excerpts per downloaded file.
# As in the pilot (runs/2026-11-26_rag_pilot.sh), both arms run at the same time, each server's models in a pair of
# streams, so that the servers' load is the same for both; Gemma and Apertus have streams of their own, at the
# servers' sampling defaults. Otherwise as in v3: the question's figures, 48,000 tokens, 590 seconds on RCP and 290 on
# CSCS. RUNS runs (default 3), three passes each so that the later ones take up what the first left failed; then
# DeepSeek-V4.1-Flash-1017, shown the figures, grades every answer (two passes), report makes one report per arm, and
# the pilot's comparison and detail scripts compare them. The excerpts used are copied into the results folder first,
# so that a later retrieval cannot change them.
# About 5,800 answers for 3 runs: some 20 hours of answers (the RCP streams take longest), then about 14 of grading.
#
# Start it from the repository, detached so that it survives closing the editor:
#   nohup caffeinate -is zsh runs/2026-11-27_rag_full.sh > results/rag-full.nohup.log 2>&1 &
# Dry run with the fake models:  FAKE=1 zsh runs/2026-11-27_rag_full.sh
# Follow it with:                tail -f results/rag-full/logs/run.log
# A second start continues where the first stopped: answers and grades already saved are skipped.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
R=results/rag-full
RUNS=${RUNS:-3}
EXAMS=(problemdb/data/{baustatik-i,baustatik-ii,geodaetische-messtechnik,geologie-und-petrographie,grundbau,hydraulik}
       problemdb/data/{hydrology,stahlbeton-i-ii,verkehrsplanung-verkehr-i,wasserbau})
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GEMMA=CSCS-Inference/google/gemma-4-31B-it
APERTUS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
FAKE_FLAG=()
if [[ -n ${FAKE:-} ]]; then  # the same steps with fake models, in a folder of their own
  R=results/rag-full-fake RCP=fake/deepseek,fake/qwen GEMMA=fake/gemma APERTUS=fake/apertus GRADER=fake/grader
  FAKE_FLAG=(--fake)
fi
PASSAGES=$R/passages.json
BASE=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude --runs $RUNS --rate 2)
mkdir -p $R/logs
LOG=$R/logs/run.log

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi
[[ -f $PASSAGES ]] || cp results/rag/rag-courses/passages.json $PASSAGES || exit 1
echo "code $(git rev-parse --short HEAD), excerpts $(shasum -a 256 $PASSAGES | cut -c1-12), runs $RUNS, started" \
  "$(date '+%Y-%m-%d %H:%M')" | tee -a $LOG

solve() {  # stream name, models, time limit, open requests, then options of the arm
  local name=$1 models=$2 limit=$3 open=$4
  shift 4
  for pass in 1 2 3; do
    echo "== $name pass $pass $(date '+%H:%M')"
    uv run python pipeline.py $FAKE_FLAG --timeout 660 --results $R solve $EXAMS --models $models $BASE \
      --time-limit $limit --parallel $open "$@"
  done >> $R/logs/solve-$name.log 2>&1
  echo "$name answered $(date '+%H:%M')" | tee -a $LOG
}
solve rcp-base $RCP 590 8 &
solve rcp-rag $RCP 590 8 --rag $PASSAGES &
solve gemma-base $GEMMA 290 4 &
solve gemma-rag $GEMMA 290 4 --rag $PASSAGES &
solve apertus-base $APERTUS 290 4 &
solve apertus-rag $APERTUS 290 4 --rag $PASSAGES &
wait
echo "answered $(date '+%H:%M')" | tee -a $LOG
grep -h "answered, " $R/logs/solve-*.log | tee -a $LOG

# A grade of a DeepSeek or Qwen answer takes about 95 seconds, so 12 requests at a time allow only about 7.5 grades a
# minute, and 13 requests a minute still drew refusals from the key's limit of 15, each of which pauses every request
# for a minute. The first start (27 Nov) graded with --parallel 12 --rate 13; on 28 Nov the script was restarted with
# 24 requests at a time and 12 a minute. On that first start, the early grading (runs/2026-11-27_rag_full_early_grade.sh)
# was still running when this grading began, and the two together went over the key's limit, so this grading now waits
# for it to finish.
while pgrep -f rag_full_early_grade.sh > /dev/null; do sleep 60; done
for pass in 1 2; do
  uv run python pipeline.py $FAKE_FLAG --results $R grade $EXAMS --allow-draft --images --model $GRADER \
    --parallel 24 --rate 12 >> $R/logs/grade.log 2>&1
done
echo "graded $(date '+%H:%M')" | tee -a $LOG
grep -h "graded, " $R/logs/grade.log | tee -a $LOG
for arm in "" "--rag $PASSAGES"; do
  uv run python pipeline.py $FAKE_FLAG --results $R report $EXAMS --allow-draft --continuations 1 ${=arm} \
    >> $R/logs/report.log 2>&1
done
uv run python runs/2026-11-26_rag_pilot_compare.py $R 2>&1 | tee -a $LOG
uv run python runs/2026-11-27_rag_pilot_details.py $R > $R/logs/details.log 2>&1
echo "done $(date '+%Y-%m-%d %H:%M')" | tee -a $LOG
