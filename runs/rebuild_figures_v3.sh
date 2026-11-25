#!/bin/zsh
# Rebuilds the report of baseline v3 (the concise harness) and every chart in docs/results/benchmark-v3.md, from the
# answers and grades in results/v3 and, for the comparison, results/v2, without any request to a model. The charts of
# the models use DeepSeek V4.1 Flash 1017 shown the figures, the grader of v3, over both runs. The charts are then
# copied into docs/results/figures/baseline-v3/, and those of the correct strategy into docs/results/figures/correct-v3/.
set -eu
cd "${0:A:h}/.."  # the repository, wherever it is
V=results/v3
REPORT="$V/_reports/10-exams~bare+concise"
DATASET=f02fc50293af4e689e6f9e0154981cc312493f1a  # the dataset of v2 and v3; another one would make every grade stale
EXAMS=(${(f)"$(ls -d problemdb/data/*/ | grep -v physik-bauing)"})

uv run python - $DATASET <<'EOF'
import sys
import exams

if exams.dataset_commit() != sys.argv[1]:
    sys.exit(f"The dataset is {exams.dataset_commit()}, not {sys.argv[1]} as in v3; check out that commit first.")
EOF

uv run python pipeline.py --results $V report "${EXAMS[@]}" --allow-draft --concise
uv run python analysis.py $REPORT --grader "DeepSeek V4.1 Flash 1017 with figures"
uv run python runs/2026-11-24_v3_vs_v2.py

OUT=docs/results/figures/baseline-v3
mkdir -p $OUT
for name in coverage overall points figures types by_exam concise_vs_v2 concise_by_exam; do
  cp "$REPORT/analysis/RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images/$name.png" $OUT/
done
echo "Figures in $OUT that differ from the last commit:"
git status --short $OUT

# The correct strategy with concise on the same parts (docs/results/correct-v3.md): its report, its charts and the
# comparison with concise by runs/2026-11-25_correct_vs_concise.py.
CORRECT="$V/_reports/10-exams~correct+concise"
uv run python pipeline.py --results $V report "${EXAMS[@]}" --allow-draft --harness correct --concise
uv run python analysis.py $CORRECT --grader "DeepSeek V4.1 Flash 1017 with figures"
uv run python runs/2026-11-25_correct_vs_concise.py
OUT=docs/results/figures/correct-v3
mkdir -p $OUT
for name in coverage overall points figures types by_exam correct_vs_concise correct_by_exam; do
  cp "$CORRECT/analysis/RCP-AIaaS_deepseek-ai_DeepSeek-V4.1-Flash-1017-images/$name.png" $OUT/
done
git status --short $OUT
