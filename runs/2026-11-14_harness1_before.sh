#!/bin/zsh
# The "before" of harness 1, 14 Nov 2026: the 429 answers of baseline v2 that were cut off at the time limit, and that
# the night run of 12 Nov (runs/2026-11-12_harness_cutoffs.sh) asked again with the continuation tool, graded again by
# DeepSeek-V4.1-Flash-1017 shown the figures. v2 was graded under the old name DeepSeek-V4.1-Flash, which the server
# no longer lists since 11 Nov, and the night run under the new name; with this script, before and after of every
# answer that changed come from the same grader. The answers are copied from results/v2 into results/harness-1/before,
# so v2 is left untouched. Empty answers get 0 without a request, so only the 93 answers that had some text are sent.
# Takes about ten minutes. Start it from the repository with:  zsh runs/2026-11-14_harness1_before.sh
set -eu
cd "${0:A:h}/.."
D=problemdb/data
B=results/harness-1/before
GRADER=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
mkdir -p $B/logs

uv run python - $B <<'EOF'
import glob, json, shutil, sys
from pathlib import Path
import exams, prompts

out = Path(sys.argv[1])
if (exams.dataset_commit(), prompts.PROMPT_VERSION) != ("f02fc50293af4e689e6f9e0154981cc312493f1a", "2026-10-23.1"):
    sys.exit("The dataset or the prompt is not v2's; nothing was copied.")
models = {"CSCS-Inference/moonshotai/Kimi-K2.7-Code", "CSCS-Inference/google/gemma-4-31B-it",
          "CSCS-Inference/swiss-ai/Apertus-v1.5-70B", "RCP-AIaaS/zai-org/GLM-5.3-Flash",
          "RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash", "RCP-AIaaS/Qwen/Qwen3.6-35B-A3B"}
copied = written = 0
for path in sorted(glob.glob("results/v2/*/answers/*/run*/*.json")):
    a = json.loads(Path(path).read_text(encoding="utf-8"))
    if a["model"] in models and a["images"] and a["finish_reason"] == "time":
        target = out / Path(path).relative_to("results/v2")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        copied += 1
        written += bool(a["answer"].strip())
if copied != 429:
    sys.exit(f"{copied} cut-off answers, not the 429 of the night run of 12 Nov.")
print(f"{copied} cut-off answers of v2 copied to {out}, {written} of them with some text")
EOF

for try in 1 2; do  # the second try grades again what failed in the first
  uv run python pipeline.py --timeout 660 --results $B grade $D --model $GRADER --items results/harness-1/full/parts/all.txt \
    --allow-draft --images --parallel 16 --rate 13 2>&1 | grep -v "^RCP\|^CSCS" | tee -a $B/logs/grade.log
done
uv run python pipeline.py --results $B report $D --items results/harness-1/full/parts/all.txt --allow-draft 2>&1 \
  | tail -3 | tee -a $B/logs/grade.log
