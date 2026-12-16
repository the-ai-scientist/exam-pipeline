# Run scripts

Each script here is one experiment as we ran it, and the date in its name is about when we wrote it. Results go into `results/`, which is not in the repository, and the write-ups are in [`docs/results/`](../docs/results/). There are two ways to use the scripts:

- **Rebuild the published figures from saved results** ([below](#rebuilding-published-figures)). This sends no request to a model, but needs the saved results of the experiments.
- **Rerun an experiment** with the shell scripts listed per experiment further down. They call `pipeline.py` with the settings of their experiment and explain the choices in their header. Each skips the answers and grades already saved, so a second start continues where the first stopped. The three scripts of 8 December also need `RUN` set to the runs to answer, such as `RUN=1 zsh runs/<script>`; the Python scripts run with `uv run python runs/<script>` and take the arguments their docstring gives. Run the shell scripts with `zsh runs/<script>`, on a computer that does not go to sleep during the hours a run takes (on a Mac, `caffeinate -is zsh runs/<script>`).

## Rebuilding published figures

| Charts | Rebuilt by | Needs |
|---|---|---|
| `docs/results/figures/baseline-v2/`, `graders-v2/`, `failure-modes/` and `harness-1/` | [`rebuild_figures.sh`](rebuild_figures.sh) | `results/v2/` and `results/harness-1/`; for the accuracy and bias charts of `graders-v2/`, also the checked reference grades of the two samples in `results/v2/samples/` |
| `docs/results/figures/baseline-v3/` and `correct-continue/` | [`rebuild_figures_v3.sh`](rebuild_figures_v3.sh) | `results/v3/`, `results/correct-continue/`, `results/v2/` |
| `docs/results/figures/rag-full/` | [`2026-11-28_rag_full_figures.py`](2026-11-28_rag_full_figures.py), given `results/rag-full` | `rag_compare.csv` of [`2026-11-26_rag_pilot_compare.py`](2026-11-26_rag_pilot_compare.py) and the report's `items.csv` (`results/rag-full/_reports/…~bare+continue/`) |
| `docs/results/figures/2x2/` | [`2026-12-10_2x2.py`](2026-12-10_2x2.py) | `results/rag-full/`, `results/correct-replayed/`, `results/rag-correct/` |
| the README's two charts, `continuation_change` in `harness-1/` and `harness_comparison` in `2x2/` | [`2026-12-10_readme_figures.py`](2026-12-10_readme_figures.py) | the tables of `2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing` and of `2026-12-10_2x2.py` |
| `ladder` in `2x2/` | [`2026-12-13_ladder_figure.py`](2026-12-13_ladder_figure.py) | nothing: the scores are written in the script |
| the two charts of the course report, `baseline_points.pdf` and `harness_changes.pdf` | [`2026-12-13_report_figures.py`](2026-12-13_report_figures.py), given the report folder | `results/v2/`, the table of `2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing` and `results/2x2/effects.csv` |

None of them sends a request to a model. The two shell scripts stop unless the question database is at the dataset commit of v2 and v3 (`f02fc50`), since another one would make every grade stale. They also redraw the charts of earlier reports into `docs/archive/figures/`, which Git ignores.

## Baselines ([baseline.md](../docs/results/baseline.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-10-23_night.sh`](2026-10-23_night.sh) | Baseline v1: eight models, two runs at 16,000 tokens; seven were given all 278 questions and gpt-oss-120b the 108 without figures; graded by Nemotron where the solution has no figure | `results/v1/` |
| [`2026-10-24_budget_pilot.sh`](2026-10-24_budget_pilot.sh) | Re-sends v1's empty answers at 32,000 and 48,000 tokens, to choose the limit of v2 | `results/_archive/pilot_budget/` |
| [`2026-11-02_v2.sh`](2026-11-02_v2.sh) | Baseline v2: the same models, two runs at 48,000 tokens or 590 seconds per answer (290 for Gemma 4 and both Apertus models) | `results/v2/` (answers) |
| [`2026-11-04_run2_grades.sh`](2026-11-04_run2_grades.sh) | Grades run 2 of v2 with the chosen grader, DeepSeek V4.1 Flash given the figures | `results/v2/` (grades) |
| [`2026-11-23_v3_concise.sh`](2026-11-23_v3_concise.sh) | Concise-prompt experiment (v3): the four models on the 241 questions without physics, run 1, then run 2 with `RUNS=2` | `results/v3/` |
| [`2026-11-24_v3_vs_v2.py`](2026-11-24_v3_vs_v2.py) | v3 against v2 on the same 235 questions, with a paired bootstrap over the problems | `results/v3/_reports/10-exams~bare+concise/analysis/…/concise_*` |

## The grader ([graders.md](../docs/results/graders.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-02_graders.sh`](2026-11-02_graders.sh) | The grader panel: six graders, nine grading passes on run 1 of v2 | `results/v2/` (grades) |
| [`2026-11-04_check_sample.py`](2026-11-04_check_sample.py) | Draws the 50 random and 25 disputed answers and compares the graders with the checked reference grades | `results/v2/samples/` |
| [`2026-11-12_grader_1017_check.py`](2026-11-12_grader_1017_check.py) | Checks the grader under its new name, DeepSeek-V4.1-Flash-1017, against v2's grades on 60 answers | `results/harness-1/grader-check/` |

## Failure modes ([failure-modes.md](../docs/results/failure-modes.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-05_ablation.sh`](2026-11-05_ablation.sh) | The figure ablation: DeepSeek V4.1 Flash and Qwen 3.6 35B answer the 164 questions with figures in the question, twice, without the figures | `results/ablation/` |
| [`2026-11-06_ablation_parts.py`](2026-11-06_ablation_parts.py) | The ablation question by question, against the variation between the two runs of v2 | `results/ablation/_reports/…/parts_vs_v2.csv` |

The tables and charts of the failure modes come from `failures.py` itself.

## The timeout continuation ([continuation.md](../docs/results/continuation.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-14_harness1_rerun.sh`](2026-11-14_harness1_rerun.sh) | On the branch `continuation` (`1fd74cf`) only: every question answered again with one continuation: Gemma, Apertus 70B and Qwen in both runs, Kimi, GLM and DeepSeek in run 1; "before" is request 1 graded on its own, "after" the continued answer | `results/harness-1/rerun/`, `rerun-request1/` |
| [`2026-11-15_harness1_rerun_compare.py`](2026-11-15_harness1_rerun_compare.py) | Before and after on the same answers, and how the answers ended; `--exclude-exam physik-bauing` gives the same on the 241 questions without physics | `results/harness-1/rerun-compare/` (`rerun-compare-without-physik-bauing/`), `docs/results/figures/harness-1/` |

<details>
<summary>The pilot and the first measurement (11 to 14 November)</summary>

These are summarised in [continuation.md](../docs/results/continuation.md#the-first-measurement).

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-11_continuation_pilot.sh`](2026-11-11_continuation_pilot.sh) | The pilot: Kimi K2.7 answers 15 questions it left empty in v2 with one continuation in mode think and in mode conclude, GLM-5.3 Flash and DeepSeek V4.1 Flash theirs without a time limit | `results/harness-1/pilot/` |
| [`2026-11-11_continuation_retry.sh`](2026-11-11_continuation_retry.sh) | Takes up the pilot's requests that the server ended | `results/harness-1/pilot/` |
| [`2026-11-11_continuation_parts.py`](2026-11-11_continuation_parts.py) | The pilot answer by answer against v2 | `results/harness-1/pilot/answers_vs_v2.csv` |
| [`2026-11-12_conclude_590.sh`](2026-11-12_conclude_590.sh) | The pilot's mode conclude again, with 590 seconds for the continuation | `results/harness-1/pilot/conclude-590/` |
| [`2026-11-12_harness_cutoffs.sh`](2026-11-12_harness_cutoffs.sh) | The 429 answers of v2 that timed out, re-sent with one continuation in mode conclude, and graded | `results/harness-1/full/` |
| [`2026-11-14_harness1_before.sh`](2026-11-14_harness1_before.sh) | The same 429 answers of v2 graded again under the grader's new name | `results/harness-1/before/` |
| [`2026-11-14_harness1_compare.py`](2026-11-14_harness1_compare.py) | v2 against v2 with the continuation, per model, and what became of each re-sent answer | `results/harness-1/compare/` |

The scripts of 11 to 14 November that send requests ran on the branch `continuation` (commits `aebf1e1` to `1fd74cf`), before the continuation became a harness component, and run only there, since they file their answers differently. The comparison scripts read the saved answers and still run on `main`.

</details>

## The corrector ([corrector.md](../docs/results/corrector.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-12-08_correct_continue.sh`](2026-12-08_correct_continue.sh) | Continuation + corrector against continuation only, both arms at the same time within each run; one run per start, `RUN=1`, `2` and `3` (runs 1 and 3 at night, run 2 during the day) | `results/correct-continue/` |
| [`2026-12-09_correct_continue.py`](2026-12-09_correct_continue.py) | The two arms compared: each run's score and the change per exam, with a paired bootstrap over the problems, and how each answer ended | `results/correct-continue/_reports/10-exams~correct+continue/analysis/…/correct_*` |

<details>
<summary>The first runs in November</summary>

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-22_multiagent-debug.sh`](2026-11-22_multiagent-debug.sh) | The correct and judge strategies with concise, one run on three questions, to debug them | `results/debug/` |
| [`2026-11-24_v3_correct.sh`](2026-11-24_v3_correct.sh) | The first run: the correct strategy (version 2) with concise on the 241 questions of v3, two runs, graded as v3 | `results/v3/` (`~correct+concise`) |
| [`2026-11-25_correct_vs_concise.py`](2026-11-25_correct_vs_concise.py) | The first run against v3's concise answers, with a paired bootstrap over the problems, and how each answer ended | `results/v3/_reports/10-exams~correct+concise/analysis/…/correct_*` |

</details>

## Retrieval-augmented generation ([rag.md](../docs/results/rag.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-27_rag_corpus.py`](2026-11-27_rag_corpus.py) | The corpus of the ten courses: the PDFs of the baugis downloads, without scans, past exams or documents that contain a question of the course's exam or the solutions of three or more of its questions | `../rag-corpus/manifest.csv` |
| [`2026-11-27_rag_full.sh`](2026-11-27_rag_full.sh) | The full run: the four models answer the 241 questions with one continuation, without and with five passages of course material, at the same time, then graded and compared; `RUNS=5` for five runs (three by default) | `results/rag-full/` |
| [`2026-11-26_rag_pilot_compare.py`](2026-11-26_rag_pilot_compare.py) | Each model's score without and with RAG, overall, per exam, per question type and by figure, with a paired bootstrap over the problems, for the pilot and the full run | `results/rag-pilot/`, `results/rag-full/` (`rag_compare.csv`) |
| [`2026-11-28_rag_full_figures.py`](2026-11-28_rag_full_figures.py) | The charts of the full run, from `rag_compare.csv` and the report's `items.csv` | `docs/results/figures/rag-full/` |
| [`2026-11-29_rag_hand_check.py`](2026-11-29_rag_hand_check.py) | The review of 30 pairs of answers without and with RAG, shown in random order with partial masking; counts the verdicts once the order is revealed and writes a local review sheet | `results/rag-full/hand-check/` (exam text, local) |

The full run reads the passages that [`retrieval.py`](../retrieval.py) wrote, from `results/rag-full/passages.json`, which it copies from `results/rag/rag-courses/` if it is missing. Its runs 1 to 3 ran on `93bb3e1`, its grading was restarted on `0168949`, and runs 4 and 5 ran on `7a3dacc`. The pilot's scripts are in `b674081`; it ran on a local merge of that commit (`5d9b25d`) that is not on GitHub.

<details>
<summary>The pilot and the diagnostics</summary>

| Script | Purpose | Output |
|---|---|---|
| [`2026-11-26_rag_pilot.sh`](2026-11-26_rag_pilot.sh) | The pilot, summarised in [rag.md](../docs/results/rag.md#the-pilot): the 35 questions of Structural Analysis I and II, three runs, without and with RAG | `results/rag-pilot/` |
| [`2026-11-27_rag_pilot_details.py`](2026-11-27_rag_pilot_details.py) | Timeouts, time and tokens of each configuration, Gemma's garbled answers, and where the passages came from | printed only |
| [`2026-11-27_rag_full_early_grade.sh`](2026-11-27_rag_full_early_grade.sh) | Grades Gemma's and Apertus's answers of the full run while DeepSeek and Qwen are still answering | `results/rag-full/` (grades) |
| [`2026-11-28_rag_full_checks.py`](2026-11-28_rag_full_checks.py) | The three questions whose solution a kept document partly contains, Gemma's garbled answers, and the corpus by kind of document | printed only |
| [`2026-11-26_gemma_sampling.py`](2026-11-26_gemma_sampling.py) | Gemma's garbled answers: `check` counts them in saved answers; `select` and `compare` belong to a sampling pilot that ran on the branch `sampling-settings` (`7e10331`, a local branch that is not on GitHub) | `results/gemma-check/`, `results/gemma-sampling-pilot/` |

</details>

## The combined harness: corrector and RAG ([combined.md](../docs/results/combined.md))

| Script | Purpose | Output |
|---|---|---|
| [`2026-12-08_correct_continue_replayed.sh`](2026-12-08_correct_continue_replayed.sh) | The corrector on the RAG run's responses without RAG, reused as the proposals (`solve --proposals`), so only the corrector's request is sent | `results/correct-replayed/` |
| [`2026-12-08_rag_correct_continue.sh`](2026-12-08_rag_correct_continue.sh) | The same on the RAG run's responses with RAG | `results/rag-correct/` |
| [`2026-12-09_correct_compare.py`](2026-12-09_correct_compare.py) | Each corrected answer against the response it corrects: the change overall, per exam, per question type, by figure and per run, and how many grades rose or fell; `--runs` limits it to given runs | `correct_compare.csv`, `correct_by_run.csv` in the results folder |
| [`2026-12-10_2x2.py`](2026-12-10_2x2.py) | The four configurations on runs 1 to 3: scores, the effect of each component without and with the other, their interaction, and the two charts | `results/2x2/`, `docs/results/figures/2x2/` |

The comparison uses runs 1 to 3 of the RAG run. Within each RAG condition, the corrected configuration replays the saved responses of the uncorrected one as its proposals, so the corrector is compared on the same responses. The responses with and without RAG were generated separately.
