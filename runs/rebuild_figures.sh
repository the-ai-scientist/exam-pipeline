#!/bin/zsh
# Rebuilds the report of baseline v2 and the charts of the docs that come from it and from the continuation, from the
# answers and grades in results/v2 and results/harness-1, without any request to a model. The other charts of the docs
# are redrawn by the scripts listed in runs/README.md. The charts of the models use DeepSeek V4.1 Flash shown the figures, the chosen
# grader, over both runs; the charts of the graders compare them on run 1, the only run they all graded, and against
# the checked reference grades (leo.json) of both samples; the failure-modes charts use the chosen grader as well.
# The charts are then copied into docs/results/figures/ and, for the archived first run of the continuation,
# docs/archive/figures/harness-1/.
set -eu
cd "${0:A:h}/.."  # the repository, wherever it is
V=results/v2
REPORT=$V/_reports/11-exams
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset of v2; another one would make every grade stale

uv run python - $DATASET <<'EOF'
import sys
import exams

if exams.dataset_commit() != sys.argv[1]:
    sys.exit(f"The dataset is {exams.dataset_commit()}, not {sys.argv[1]} as in v2; check out that commit first.")
EOF

uv run python pipeline.py --results $V report problemdb/data --allow-draft
uv run python analysis.py $REPORT --grader "DeepSeek V4.1 Flash with figures"
uv run python graders.py $REPORT
for sample in check-50 check-disputed; do
  uv run python runs/2026-11-04_check_sample.py --sample $sample compare --reference leo.json
done
uv run python runs/2026-11-04_check_sample.py charts --reference leo.json
uv run python failures.py $REPORT --grader "DeepSeek V4.1 Flash with figures"

mkdir -p docs/results/figures/baseline-v2 docs/results/figures/graders-v2 docs/results/figures/failure-modes
for name in coverage overall points figures types by_exam; do
  cp $REPORT/analysis/RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-images/$name.png docs/results/figures/baseline-v2/
done
for name in ranking consensus family images; do
  cp $REPORT/graders/$name.png docs/results/figures/graders-v2/
done
for name in accuracy bias; do
  cp $V/samples/${name}_vs_leo.png docs/results/figures/graders-v2/$name.png
done
for name in ways_types ways_exams; do
  cp $REPORT/failures/RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-images/$name.png docs/results/figures/failure-modes/
done
# harness 1, from results/harness-1: v2 before and after the continuation tool (first run, archived), and the run on
# every answer with the first request alone against the continued answer
uv run python runs/2026-11-14_harness1_compare.py --charts docs/archive/figures/harness-1
uv run python runs/2026-11-15_harness1_rerun_compare.py --charts docs/results/figures/harness-1
echo "Figures in docs/results/figures that differ from the last commit:"
git status --short docs/results/figures/baseline-v2 docs/results/figures/graders-v2 docs/results/figures/failure-modes \
  docs/results/figures/harness-1 docs/archive/figures/harness-1
