# Run scripts

Each script here is one experiment as we ran it; the date in its name is about when we wrote it. They call `pipeline.py` with the settings of that experiment, and their header explains the choices. Results go into `results/` (local, not in git); the write-ups are in [`docs/`](../docs/).

| Script | What it does | Output | Status |
|---|---|---|---|
| [`2026-10-23_night.sh`](2026-10-23_night.sh) | Baseline v1: 7 models answer all 278 parts twice at 16,000 tokens (gpt-oss-120b the parts without figures), Nemotron grades the parts without solution figures | `results/v1/` | history ([report](../docs/history/archive/baseline-v1.md)) |
| [`2026-10-24_budget_pilot.sh`](2026-10-24_budget_pilot.sh) | Answers again the parts the reasoning models left empty, at 32,000 and 48,000 tokens, to choose the limit of v2 (run on 1 November) | `results/_archive/pilot_budget/` | history |
| [`2026-11-02_v2.sh`](2026-11-02_v2.sh) | Baseline v2: the same models answer the parts twice at 48,000 tokens or 590 seconds | `results/v2/` (answers) | current |
| [`2026-11-02_graders.sh`](2026-11-02_graders.sh) | The grader panel: six graders, nine grading passes on run 1 of v2 | `results/v2/` (grades) | current |
| [`2026-11-04_run2_grades.sh`](2026-11-04_run2_grades.sh) | Grades run 2 of v2 with the chosen grader, DeepSeek V4.1 Flash shown the figures | `results/v2/` (grades) | current |
| [`2026-11-04_check_sample.py`](2026-11-04_check_sample.py) | The check of the graders: draws 50 random and 25 disputed answers, the reference grades, the comparison and its charts | `results/v2/samples/` | current |
| [`2026-11-05_ablation.sh`](2026-11-05_ablation.sh) | The figure ablation: DeepSeek V4.1 Flash and Qwen 3.6 35B answer the 164 parts with figures in the question twice without the figures, graded as in v2 | `results/ablation/` | current |
| [`2026-11-06_ablation_parts.py`](2026-11-06_ablation_parts.py) | The figure ablation part by part: each of the 164 parts with and without its figures, against the noise between the two runs of v2 | `results/ablation/_reports/…/parts_vs_v2.csv` | current |
| [`2026-11-22_multiagent-debug.sh`](2026-11-22_multiagent-debug.sh) | The correct and judge strategies with concise, one run on the three debug parts | `results/debug/` | history |
| [`2026-11-23_v3_concise.sh`](2026-11-23_v3_concise.sh) | Baseline v3: the four models answer the 241 parts of the ten civil engineering exams (physics left out) with the concise harness, run 1 and then run 2 with `RUNS=2`, graded by DeepSeek V4.1 Flash 1017 ([write-up](../docs/results/benchmark-v3.md)) | `results/v3/` | current |
| [`2026-11-24_v3_correct.sh`](2026-11-24_v3_correct.sh) | The correct strategy (version 2) with concise on the 241 parts of v3, two runs, graded as v3, to compare with v3's two concise runs ([write-up](../docs/results/correct-v3.md)) | `results/v3/` (`~correct+concise`) | current |
| [`2026-11-25_correct_vs_concise.py`](2026-11-25_correct_vs_concise.py) | The correct strategy against v3's concise on the same parts: the score of each run and the change per exam, with a paired bootstrap over the problems, and how each answer ended ([write-up](../docs/results/correct-v3.md)) | `results/v3/_reports/10-exams~correct+concise/analysis/…/correct_*` | current |
| [`2026-11-24_v3_vs_v2.py`](2026-11-24_v3_vs_v2.py) | Baseline v3 against v2 on the same 235 parts: the score of each run and the change per exam, with a paired bootstrap over the problems | `results/v3/_reports/10-exams~bare+concise/analysis/…/concise_*` | current |
| [`rebuild_figures_v3.sh`](rebuild_figures_v3.sh) | Rebuilds the v3 report and every chart of [benchmark-v3.md](../docs/results/benchmark-v3.md), and those of the correct strategy ([correct-v3.md](../docs/results/correct-v3.md)), and copies them into `docs/results/figures/` | `docs/results/figures/baseline-v3/`, `correct-v3/` | current |
| [`rebuild_figures.sh`](rebuild_figures.sh) | Rebuilds the v2 report and every chart used in the docs, and copies them into `docs/results/figures/` | `docs/results/figures/baseline-v2/`, `graders-v2/`, `failure-modes/` | current |

The scripts that started the server requests (`night`, `budget_pilot`, `v2`, `graders`, `run2_grades`, `ablation`) can be run again: each one skips the answers and grades already saved, so a second start continues where the first stopped. Run them with `caffeinate -is zsh runs/<script>` so that the Mac does not sleep.
