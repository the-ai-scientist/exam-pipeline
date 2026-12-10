#!/bin/zsh
# The correct strategy with the continuation, against the bare strategy with the continuation, in the same night.
#
# The four models of v3 answer the 241 parts of the ten civil engineering exams (physics left out) in two arms at the
# same time: bare+continue (one request) and correct+continue (a proposer, then a corrector), each request cut off at
# the time limit continued once in mode conclude (docs/harnesses/continuation.md). No concise modifier: the
# continuation takes over its purpose, and bare+continue is the baseline of the RAG run (docs/results/rag-full.md).
# The correct comparison of 24 Nov (docs/results/correct-v3.md) set correct against a baseline of another night, and
# the server's speed then decided most of the difference, so here both arms always run together, each server's models
# in a pair of streams. Otherwise as in v3: the question's figures, 48,000 tokens, 590 seconds per request on RCP and
# 290 on CSCS, DeepSeek-V4.1-Flash-1017 shown the figures as grader.
#
# One run per night: RUN=1, then RUN=2 and RUN=3 on later nights; each night is a fair comparison by itself. A run is
# about 3,000 requests (correct makes two per answer, plus the continuations) at 12 a minute in all, split between
# the streams in proportion to their requests: about 5 hours of answers, then about 3 of grading.
#
# Start it from the repository, detached, with the Mac open and plugged in (a closed lid stalls it):
#   RUN=1 nohup caffeinate -dims zsh runs/2026-12-08_correct_continue.sh > results/correct-continue.nohup.log 2>&1 &
# Dry run with the fake models:  FAKE=1 RUN=1 zsh runs/2026-12-08_correct_continue.sh
# Follow it with:                tail -f results/correct-continue/logs/run.log
# A second start continues where the first stopped: answers and grades already saved are skipped.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
R=results/correct-continue
RUN=${RUN:?set RUN to the run of this night, such as RUN=1}
RUNS=3
EXAMS=(problemdb/data/{baustatik-i,baustatik-ii,geodaetische-messtechnik,geologie-und-petrographie,grundbau,hydraulik}
       problemdb/data/{hydrology,stahlbeton-i-ii,verkehrsplanung-verkehr-i,wasserbau})
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GEMMA=CSCS-Inference/google/gemma-4-31B-it
APERTUS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
FAKE_FLAG=()
if [[ -n ${FAKE:-} ]]; then  # the same steps with fake models, in a folder of their own
  R=results/correct-continue-fake RCP=fake/deepseek,fake/qwen GEMMA=fake/gemma APERTUS=fake/apertus GRADER=fake/grader
  FAKE_FLAG=(--fake)
fi
BASE=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude --runs $RUNS --run $RUN)
mkdir -p $R/logs
LOG=$R/logs/run.log

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi
echo "code $(git rev-parse --short HEAD), run $RUN, started $(date '+%Y-%m-%d %H:%M')" | tee -a $LOG

solve() {  # stream name, models, time limit, open requests, requests a minute, then options of the arm
  local name=$1 models=$2 limit=$3 open=$4 rate=$5
  shift 5
  for pass in 1 2 3; do  # the later passes answer again only what failed, such as a reply the server cut off
    echo "== $name run $RUN pass $pass $(date '+%H:%M')"
    uv run python pipeline.py $FAKE_FLAG --timeout 660 --results $R solve $EXAMS --models $models $BASE \
      --time-limit $limit --parallel $open --rate $rate "$@"
  done >> $R/logs/solve-$name-run$RUN.log 2>&1
  echo "$name answered $(date '+%H:%M')" | tee -a $LOG
}
# 12 requests a minute in all (13 drew refusals from the key's limit of 15 in the RAG run), split by the requests
# each stream makes: correct makes about twice as many as bare, and RCP's stream holds two models.
solve rcp-bare $RCP 590 8 2 &
solve rcp-correct $RCP 590 16 4 --harness correct &
solve gemma-bare $GEMMA 290 4 1 &
solve gemma-correct $GEMMA 290 4 2 --harness correct &
solve apertus-bare $APERTUS 290 4 1 &
solve apertus-correct $APERTUS 290 4 2 --harness correct &
wait
echo "answered $(date '+%H:%M')" | tee -a $LOG
grep -h "answered, " $R/logs/solve-*-run$RUN.log | tee -a $LOG

# Two grading passes: the second grades what the first could not. 24 requests at a time and 12 a minute, as in the
# RAG run, since a grade of a DeepSeek or Qwen answer takes about 95 seconds.
for pass in 1 2; do
  uv run python pipeline.py $FAKE_FLAG --results $R grade $EXAMS --allow-draft --images --model $GRADER \
    --parallel 24 --rate 12 >> $R/logs/grade-run$RUN.log 2>&1
done
echo "graded $(date '+%H:%M')" | tee -a $LOG
grep -h "graded, " $R/logs/grade-run$RUN.log | tee -a $LOG
for arm in bare correct; do
  uv run python pipeline.py $FAKE_FLAG --results $R report $EXAMS --allow-draft --harness $arm --continuations 1 \
    >> $R/logs/report.log 2>&1
done
tail -20 $R/logs/report.log | grep -E "run$RUN|->" | tee -a $LOG
echo "done $(date '+%Y-%m-%d %H:%M')" | tee -a $LOG
