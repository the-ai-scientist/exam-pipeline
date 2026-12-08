#!/bin/zsh
# The whole harness on the full bench: the correct strategy with the continuation and the excerpts of course material,
# built on the answers of the RAG run.
#
# The correct strategy asks a proposer, then a corrector (docs/harnesses/strategies/correct.md). Its proposer sends the
# same requests as the bare strategy's one agent, so the answers of the RAG run's arm bare+continue+rag-courses
# (runs/2026-11-27_rag_full.sh, five runs, results/rag-full/) serve as the proposals: solve --proposals replays each
# one's requests, its continuation included, and only the corrector is asked, with the continuation and the same five
# excerpts in its requests. Each answer of correct+continue+rag-courses is thus paired with the RAG run's answer it
# builds on, and the comparison of the two measures the corrector alone, on the same proposals and without the noise
# of a second proposal; the night of this run touches only the corrector's requests. A part whose RAG answer is
# missing, or was given with other settings, fails instead of asking a new proposal (one: Apertus, Hydraulik 4.d,
# run 1, which the RAG run never received). Before the run of 8 December, a check with the fake backend replayed all
# 4,819 proposals of the five runs, 439 of them with a continuation, without asking a single proposer.
#
# Everything else is as in the RAG run: the question's figures, 48,000 tokens and 590 seconds per agent on RCP, 290 on
# CSCS, the same excerpts (copied and checked against that run's fingerprint), the servers' sampling defaults, and
# DeepSeek-V4.1-Flash-1017, shown the figures, as grader. The streams put the RAG run's load on each server, 16 open
# requests on RCP and 8 on each CSCS model, at 12 requests a minute in all. A run is about 1,050 requests (one
# correction per answer, plus the continuations): about 3 hours of answers, RCP's two models taking longest, and about
# 1.5 hours of grading.
#
# Choose the runs with RUN, one or several, such as RUN="1 2 3"; they are answered one after the other, then graded.
# Start it from the repository, detached, with the Mac open and plugged in (a closed lid stalls it):
#   RUN="1 2 3" nohup caffeinate -dims zsh runs/2026-12-08_rag_correct_continue.sh > results/rag-correct.nohup.log 2>&1 &
# Dry run with the fake models:  FAKE=1 RUN="1 2" zsh runs/2026-12-08_rag_correct_continue.sh
# Follow it with:                tail -f results/rag-correct/logs/run.log
# A second start continues where the first stopped: answers and grades already saved are skipped.
set -u
trap 'trap - INT TERM HUP; kill 0' INT TERM HUP
cd "${0:A:h}/.."
export PYTHONUNBUFFERED=1
R=results/rag-correct
RUN=${RUN:?set RUN to the runs to answer, such as RUN=1 or RUN=\"1 2 3\"}
PROPOSALS=results/rag-full                  # the RAG run, whose answers with the excerpts become the proposals
EXCERPTS_SHA=14adef6c8989                   # the fingerprint of its excerpts, as its log records it
EXAMS=(problemdb/data/{baustatik-i,baustatik-ii,geodaetische-messtechnik,geologie-und-petrographie,grundbau,hydraulik}
       problemdb/data/{hydrology,stahlbeton-i-ii,verkehrsplanung-verkehr-i,wasserbau})
RCP=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017,RCP-AIaaS/Qwen/Qwen3.6-35B-A3B
GEMMA=CSCS-Inference/google/gemma-4-31B-it
APERTUS=CSCS-Inference/swiss-ai/Apertus-v1.5-70B
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
FAKE_FLAG=()
if [[ -n ${FAKE:-} ]]; then  # the same steps with fake models, in folders of their own
  R=results/rag-correct-fake PROPOSALS=results/rag-correct-fake-proposals
  RCP=fake/deepseek,fake/qwen GEMMA=fake/gemma APERTUS=fake/apertus GRADER=fake/grader
  FAKE_FLAG=(--fake)
fi
PASSAGES=$R/passages.json
SETTINGS=(--allow-draft --images --max-tokens 48000 --continuations 1 --continue-mode conclude --rag $PASSAGES)
mkdir -p $R/logs
LOG=$R/logs/run.log

if [[ -z ${FAKE:-} && -n $(git status --porcelain --untracked-files=no) ]]; then
  echo "The code has uncommitted changes; commit them first, so that the log names the code that ran."
  exit 1
fi
[[ -f $PASSAGES ]] || cp results/rag-full/passages.json $PASSAGES || exit 1
if [[ $(shasum -a 256 $PASSAGES | cut -c1-12) != $EXCERPTS_SHA ]]; then
  echo "$PASSAGES is not the RAG run's set of excerpts ($EXCERPTS_SHA); the proposals would not be replayed."
  exit 1
fi
if [[ -n ${FAKE:-} ]]; then  # fake bare answers with the excerpts, to take the proposals from
  for limit models in 590 $RCP 290 $GEMMA 290 $APERTUS; do
    uv run python pipeline.py --fake --results $PROPOSALS solve $EXAMS --models $models $SETTINGS --runs 5 \
      --time-limit $limit --parallel 8 > /dev/null
  done
fi
echo "code $(git rev-parse --short HEAD), excerpts $EXCERPTS_SHA, proposals from $PROPOSALS, runs $RUN, started" \
  "$(date '+%Y-%m-%d %H:%M')" | tee -a $LOG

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
  --rag $PASSAGES > $R/logs/report.log 2>&1
grep -E ", graded by |^-> " $R/logs/report.log | tee -a $LOG
echo "done $(date '+%Y-%m-%d %H:%M')" | tee -a $LOG
