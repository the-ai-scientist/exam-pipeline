#!/bin/zsh
# The correct strategy with the continuation on the full bench, built on the answers of the RAG run without excerpts.
#
# The twin of runs/2026-12-08_rag_correct_continue.sh, without the excerpts. The correct strategy asks a proposer, then
# a corrector (docs/harnesses/strategies/correct.md), and its proposer sends the same requests as the bare strategy's
# one agent, so the answers of the RAG run's arm bare+continue (runs/2026-11-27_rag_full.sh, five runs,
# results/rag-full/) serve as the proposals: solve --proposals replays each one's requests, its continuation included,
# and only the corrector is asked. Each answer of correct+continue is thus paired with the RAG run's answer it builds
# on. Together with that run's two arms and the twin script's correct+continue+rag-courses, this gives the four arms
# continue, continue+RAG, continue+correct and continue+RAG+correct, all on the same five runs of proposals. A part
# whose answer is missing, or was given with other settings, fails instead of asking a new proposal. A check with the
# fake backend on 8 December replayed all 4,820 proposals of the five runs, 339 of them with a continuation.
#
# Everything else is as in the RAG run: the question's figures, 48,000 tokens and 590 seconds per agent on RCP, 290 on
# CSCS, the servers' sampling defaults, and DeepSeek-V4.1-Flash-1017, shown the figures, as grader; the streams put
# the RAG run's load on each server, 16 open requests on RCP and 8 on each CSCS model, at 12 requests a minute in all.
# A run is about 1,050 requests: about 2 hours of answers, then about 1.5 of grading (measured on the twin, 8 Dec).
#
# Choose the runs with RUN, one or several, such as RUN="1 2 3"; they are answered one after the other, then graded.
# Elsewhere than on Leo's Mac, put the RAG run's answers without excerpts (results/rag-full/*/answers/*~bare+continue-
# images/) at the same place first; they hold exam text, so they are shared only privately.
# Start it from the repository, detached, with the Mac open and plugged in (a closed lid stalls it):
#   RUN="1 2 3" nohup caffeinate -dims zsh runs/2026-12-08_correct_continue_replayed.sh > results/correct-replayed.nohup.log 2>&1 &
# Dry run with the fake models:  FAKE=1 RUN="1 2" zsh runs/2026-12-08_correct_continue_replayed.sh
# Follow it with:                tail -f results/correct-replayed/logs/run.log
# A second start continues where the first stopped: answers and grades already saved are skipped.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
R=results/correct-replayed
RUN=${RUN:?set RUN to the runs to answer, such as RUN=1 or RUN=\"1 2 3\"}
PROPOSALS=results/rag-full                  # the RAG run, whose answers without excerpts become the proposals
EXAMS=(problemdb/data/{baustatik-i,baustatik-ii,geodaetische-messtechnik,geologie-und-petrographie,grundbau,hydraulik}
       problemdb/data/{hydrology,stahlbeton-i-ii,verkehrsplanung-verkehr-i,wasserbau})
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GEMMA=CSCS-Inference/google/gemma-4-31B-it
APERTUS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
FAKE_FLAG=()
if [[ -n ${FAKE:-} ]]; then  # the same steps with fake models, in folders of their own
  R=results/correct-replayed-fake PROPOSALS=results/correct-replayed-fake-proposals
  RCP=fake/deepseek,fake/qwen GEMMA=fake/gemma APERTUS=fake/apertus GRADER=fake/grader
  FAKE_FLAG=(--fake)
fi
SETTINGS=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude)
mkdir -p $R/logs
LOG=$R/logs/run.log

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi
found=($PROPOSALS/*/answers/*'~bare+continue-images'(N/))
if [[ -z ${FAKE:-} ]] && (( ${#found} == 0 )); then
  echo "No answers of the RAG run without excerpts in $PROPOSALS; put them there first."
  exit 1
fi
if [[ -n ${FAKE:-} ]]; then  # fake bare answers, to take the proposals from
  for limit models in 590 $RCP 290 $GEMMA 290 $APERTUS; do
    uv run python pipeline.py --fake --results $PROPOSALS solve $EXAMS --models $models $SETTINGS --runs 5 \
      --time-limit $limit --parallel 8 > /dev/null
  done
fi
echo "code $(git rev-parse --short HEAD), proposals from $PROPOSALS, runs $RUN, started $(date '+%Y-%m-%d %H:%M')" \
  | tee -a $LOG

solve() {  # stream name, models, time limit, open requests, requests a minute
  local name=$1 models=$2 limit=$3 open=$4 rate=$5
  for run in ${=RUN}; do
    for pass in 1 2 3; do  # the later passes answer again only what failed, such as a reply the server cut off
      echo "== $name run $run pass $pass $(date '+%H:%M')"
      uv run python pipeline.py $FAKE_FLAG --timeout 660 --results $R solve $EXAMS --models $models $SETTINGS \
        --harness correct --proposals $PROPOSALS --run $run --time-limit $limit --parallel $open --rate $rate
    done >> $R/logs/solve-$name-run$run.log 2>&1
    echo "$name run $run answered $(date '+%H:%M')" | tee -a $LOG
  done
}
solve rcp $RCP 590 16 6 &
solve gemma $GEMMA 290 8 3 &
solve apertus $APERTUS 290 8 3 &
wait
echo "answered $(date '+%H:%M')" | tee -a $LOG
for run in ${=RUN}; do grep -h "answered, " $R/logs/solve-*-run$run.log; done | tee -a $LOG

# Two grading passes: the second grades what the first could not. 24 requests at a time and 12 a minute, as in the
# RAG run, since a grade of a DeepSeek or Qwen answer takes about 95 seconds.
for pass in 1 2; do
  uv run python pipeline.py $FAKE_FLAG --results $R grade $EXAMS --allow-draft --images --model $GRADER \
    --parallel 24 --rate 12 >> $R/logs/grade.log 2>&1
done
echo "graded $(date '+%H:%M')" | tee -a $LOG
grep -h "graded, " $R/logs/grade.log | tail -2 | tee -a $LOG
uv run python pipeline.py $FAKE_FLAG --results $R report $EXAMS --allow-draft --harness correct --continuations 1 \
  > $R/logs/report.log 2>&1
grep -E ", graded by |^-> " $R/logs/report.log | tee -a $LOG
echo "done $(date '+%Y-%m-%d %H:%M')" | tee -a $LOG
