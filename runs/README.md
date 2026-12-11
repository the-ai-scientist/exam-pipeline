# Run scripts

Each script here is one experiment as we ran it, and the date in its name is about when we wrote it. The shell scripts call `pipeline.py` with the settings of their experiment and explain the choices in their header, and the Python scripts compare or chart the results. Results go into `results/`, which is not in the repository, and the write-ups are in [`docs/results/`](../docs/results/).

The shell scripts that send requests can be started again: each one skips the answers and grades already saved, so a second start continues where the first stopped. Run them with `zsh runs/<script>`, on a computer that does not go to sleep during the hours a run takes (on a Mac, `caffeinate -is zsh runs/<script>`).

## Redrawing the charts of the docs

| Charts | Redrawn by | From |
|---|---|---|
| `docs/results/figures/baseline-v2/`, `graders-v2/`, `failure-modes/` and `harness-1/` | [`rebuild_figures.sh`](rebuild_figures.sh) | `results/v2/`, `results/harness-1/` |
| `docs/results/figures/baseline-v3/` and `correct-continue/` | [`rebuild_figures_v3.sh`](rebuild_figures_v3.sh) | `results/v3/`, `results/correct-continue/`, `results/v2/` |
| `docs/results/figures/rag-full/` | [`2026-11-28_rag_full_figures.py`](2026-11-28_rag_full_figures.py), given `results/rag-full` | `rag_compare.csv` of [`2026-11-26_rag_pilot_compare.py`](2026-11-26_rag_pilot_compare.py) |
| `docs/results/figures/2x2/` | [`2026-12-10_2x2.py`](2026-12-10_2x2.py) | `results/rag-full/`, `results/correct-replayed/`, `results/rag-correct/` |
| the README's two charts, `continuation_change` in `harness-1/` and `harness_comparison` in `2x2/` | [`2026-12-10_readme_figures.py`](2026-12-10_readme_figures.py) | the tables of `2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing` and of `2026-12-10_2x2.py` |

None of them sends a request to a model. The two shell scripts also redraw the charts of earlier reports into `docs/archive/figures/`, which Git ignores. The data of v3 and of the corrector's December runs are on Théo's computer, so `rebuild_figures_v3.sh` runs there.

## Baselines ([baseline.md](../docs/results/baseline.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-10-23_night.sh`](2026-10-23_night.sh) | Baseline v1: seven models answer all 278 questions twice at 16,000 tokens and gpt-oss-120b the 108 without figures, Nemotron grades the questions without solution figures | `results/v1/` |
| [`2026-10-24_budget_pilot.sh`](2026-10-24_budget_pilot.sh) | Re-sends the questions that the reasoning models left empty in v1, at 32,000 and 48,000 tokens, to choose the limit of v2 (run on 1 November) | `results/_archive/pilot_budget/` |
| [`2026-11-02_v2.sh`](2026-11-02_v2.sh) | Baseline v2: the same models answer the questions twice at 48,000 tokens or 590 seconds | `results/v2/` (answers) |
| [`2026-11-04_run2_grades.sh`](2026-11-04_run2_grades.sh) | Grades run 2 of v2 with the chosen grader, DeepSeek V4.1 Flash given the figures | `results/v2/` (grades) |
| [`2026-11-23_v3_concise.sh`](2026-11-23_v3_concise.sh) | Concise-prompt experiment (v3): the four models answer the 241 questions of the ten exams (physics left out) with the concise note, run 1 and then run 2 with `RUNS=2`, graded by DeepSeek V4.1 Flash | `results/v3/` |
| [`2026-11-24_v3_vs_v2.py`](2026-11-24_v3_vs_v2.py) | The concise-prompt experiment (v3) against baseline v2 on the same 235 questions: the score of each run and the change per exam, with a paired bootstrap over the problems | `results/v3/_reports/10-exams~bare+concise/analysis/…/concise_*` |

## The grader ([graders.md](../docs/results/graders.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-11-02_graders.sh`](2026-11-02_graders.sh) | The grader panel: six graders, nine grading passes on run 1 of v2 | `results/v2/` (grades) |
| [`2026-11-04_check_sample.py`](2026-11-04_check_sample.py) | The check of the graders: draws 50 random and 25 disputed answers, the reference grades, the comparison and its charts | `results/v2/samples/` |
| [`2026-11-12_grader_1017_check.py`](2026-11-12_grader_1017_check.py) | Checks the grader under its new name DeepSeek-V4.1-Flash-1017 against v2's grades on 60 answers | `results/harness-1/grader-check/` |

## Failure modes ([failure-modes.md](../docs/results/failure-modes.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-11-05_ablation.sh`](2026-11-05_ablation.sh) | The figure ablation: DeepSeek V4.1 Flash and Qwen 3.6 35B answer the 164 questions with figures in the question twice without the figures, graded as in v2 | `results/ablation/` |
| [`2026-11-06_ablation_parts.py`](2026-11-06_ablation_parts.py) | The figure ablation question by question: each of the 164 questions with and without its figures, against the variation between the two runs of v2 | `results/ablation/_reports/…/parts_vs_v2.csv` |

The tables and charts of the failure modes come from `failures.py` itself.

## The timeout continuation ([continuation.md](../docs/results/continuation.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-11-14_harness1_rerun.sh`](2026-11-14_harness1_rerun.sh) | Every answer with one continuation: Gemma, Apertus 70B and Qwen in both runs, Kimi, GLM and DeepSeek in run 1; "before" is request 1 graded on its own, "after" the continued answer | `results/harness-1/rerun/`, `rerun-request1/` |
| [`2026-11-15_harness1_rerun_compare.py`](2026-11-15_harness1_rerun_compare.py) | Before and after on the same answers, and how the answers ended; `--exclude-exam physik-bauing` gives the same on the 241 questions of v3 | `results/harness-1/rerun-compare/` (`rerun-compare-without-physik-bauing/`), `docs/results/figures/harness-1/` |

The pilot and the first run, summarised in [continuation.md](../docs/results/continuation.md#the-first-measurement):

| Script | What it does | Output |
|---|---|---|
| [`2026-11-11_continuation_pilot.sh`](2026-11-11_continuation_pilot.sh) | Kimi K2.7 answers 15 questions it left empty in v2 with one continuation in mode think and in mode conclude, GLM-5.3 Flash and DeepSeek V4.1 Flash theirs without a time limit | `results/harness-1/pilot/` |
| [`2026-11-11_continuation_retry.sh`](2026-11-11_continuation_retry.sh) | Takes up the pilot's requests that the server ended | `results/harness-1/pilot/` |
| [`2026-11-11_continuation_parts.py`](2026-11-11_continuation_parts.py) | The pilot answer by answer against v2 | `results/harness-1/pilot/answers_vs_v2.csv` |
| [`2026-11-12_conclude_590.sh`](2026-11-12_conclude_590.sh) | The pilot's mode conclude again, with 590 seconds for the continuation | `results/harness-1/pilot/conclude-590/` |
| [`2026-11-12_harness_cutoffs.sh`](2026-11-12_harness_cutoffs.sh) | The 429 answers of v2 that timed out, re-sent with one continuation in mode conclude, and graded | `results/harness-1/full/` |
| [`2026-11-14_harness1_before.sh`](2026-11-14_harness1_before.sh) | Grades the same 429 answers of v2 again under the grader's new name, so that before and after come from the same grader | `results/harness-1/before/` |
| [`2026-11-14_harness1_compare.py`](2026-11-14_harness1_compare.py) | v2 against v2 with the continuation, per model, and what became of each re-sent answer | `results/harness-1/compare/` |

The scripts of 11 to 14 November that send requests ran on the branch `continuation` (commits `aebf1e1` to `1fd74cf`), before the continuation became a component of the harnesses. Their answers are filed like v2's, in the model's own folder, and record the requests in `rounds`. On `main`, `--continuations` saves the answers under `<model>~bare+continue[-images]` with a `trace` instead, so these scripts run only on that branch. The comparison scripts read the saved answers and still run on `main`.

## The corrector ([corrector.md](../docs/results/corrector.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-11-22_multiagent-debug.sh`](2026-11-22_multiagent-debug.sh) | The correct and judge strategies with concise, one run on three questions, to debug them | `results/debug/` |
| [`2026-11-24_v3_correct.sh`](2026-11-24_v3_correct.sh) | The first run: the correct strategy (version 2) with concise on the 241 questions of v3, two runs, graded as v3 | `results/v3/` (`~correct+concise`) |
| [`2026-11-25_correct_vs_concise.py`](2026-11-25_correct_vs_concise.py) | The first run against v3's concise answers on the same questions, with a paired bootstrap over the problems, and how each answer ended | `results/v3/_reports/10-exams~correct+concise/analysis/…/correct_*` |
| [`2026-12-08_correct_continue.sh`](2026-12-08_correct_continue.sh) | Correct with the continuation against bare with the continuation, both configurations at the same time, one run per night (`RUN=1`, `2`, `3`) | `results/correct-continue/` |
| [`2026-12-09_correct_continue.py`](2026-12-09_correct_continue.py) | The comparison of the two configurations: the score of each run and the change per exam, with a paired bootstrap over the problems, and how each answer ended | `results/correct-continue/_reports/10-exams~correct+continue/analysis/…/correct_*` |

## Retrieval-augmented generation ([rag.md](../docs/results/rag.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-11-27_rag_corpus.py`](2026-11-27_rag_corpus.py) | The corpus of the ten courses: adds the PDFs of the baugis downloads (loose or in zips) to `rag-corpus/manifest.csv`, leaving out scans, past exams and any document that contains a question of the course's exam or the solutions of 3 or more of its questions | `../rag-corpus/` |
| [`2026-11-27_rag_full.sh`](2026-11-27_rag_full.sh) | The full run: the four models answer the 241 questions five times (`RUNS=5`; three by default) with one continuation, with and without five RAG passages from their course's material (`rag-courses`), at the same time, then graded and compared | `results/rag-full/` |
| [`2026-11-27_rag_full_early_grade.sh`](2026-11-27_rag_full_early_grade.sh) | Grades the answers of Gemma and Apertus as soon as their streams are done, while DeepSeek and Qwen still answer, so that the run ends about 7 hours sooner; the grades are the same | `results/rag-full/` (grades) |
| [`2026-11-26_rag_pilot_compare.py`](2026-11-26_rag_pilot_compare.py) | Each model's score without and with RAG, on all exams, per exam, per question type and by figure, with a paired bootstrap over the problems, for the pilot and the full run | `results/rag-pilot/`, `results/rag-full/` (`rag_compare.csv`) |
| [`2026-11-28_rag_full_checks.py`](2026-11-28_rag_full_checks.py) | The checks asked for by the review: the three questions whose solution a kept document partly contains, Gemma's garbled answers, and the corpus by kind of document | printed only |
| [`2026-11-28_rag_full_figures.py`](2026-11-28_rag_full_figures.py) | The charts of the full run, from `rag_compare.csv` | `docs/results/figures/rag-full/` |
| [`2026-11-29_rag_hand_check.py`](2026-11-29_rag_hand_check.py) | The blind comparison: 30 pairs of answers to explanation and multiple-choice questions, without and with RAG, shown in a random order; records the verdicts, counts them once unblinded and writes a local review sheet | `results/rag-full/hand-check/` (exam text, local) |
| [`2026-11-26_gemma_sampling.py`](2026-11-26_gemma_sampling.py) | Gemma's garbled answers: `check` counts them in the saved answers of v1, v2 and the continuation against Apertus 70B and Qwen; `select` and `compare` belong to a sampling pilot that ran on the branch `sampling-settings` (`7e10331`, not merged) and found that no sampling setting made the garbling rarer | `results/gemma-check/`, `results/gemma-sampling-pilot/` |
| [`2026-11-26_rag_pilot.sh`](2026-11-26_rag_pilot.sh) | The pilot, summarised in [rag.md](../docs/results/rag.md#the-pilot): the 35 questions of Structural Analysis I and II three times, without and with RAG | `results/rag-pilot/` |
| [`2026-11-27_rag_pilot_details.py`](2026-11-27_rag_pilot_details.py) | The pilot in detail: timeouts, time and tokens of each configuration, Gemma's garbled answers, and where the passages came from | printed only |

The full run's runs 1 to 3 ran on `93bb3e1`, its grading was restarted on `0168949`, and runs 4 and 5 ran on `7a3dacc`. The pilot ran on `5d9b25d`.

## The combined harness: corrector and RAG ([combined.md](../docs/results/combined.md))

| Script | What it does | Output |
|---|---|---|
| [`2026-12-08_correct_continue_replayed.sh`](2026-12-08_correct_continue_replayed.sh) | correct+continue on the 241 questions, with the full RAG run's responses without RAG reused as the proposals (`solve --proposals`), so only the corrector's request is sent | `results/correct-replayed/` |
| [`2026-12-08_rag_correct_continue.sh`](2026-12-08_rag_correct_continue.sh) | The same with RAG, correct+continue+rag-courses, on the RAG run's responses with RAG | `results/rag-correct/` |
| [`2026-12-09_correct_compare.py`](2026-12-09_correct_compare.py) | Each corrected answer paired with the answer it corrects: the corrector's change on all exams, per exam, per question type and by figure, in each run, and how many answers it raised or lowered; `--runs` limits it to given runs | `correct_compare.csv`, `correct_by_run.csv` in the results folder |
| [`2026-12-10_2x2.py`](2026-12-10_2x2.py) | The four configurations on the same initial responses of runs 1 to 3: each configuration's score, the effect of each component without and with the other, their interaction, and the two charts | `results/2x2/`, `docs/results/figures/2x2/` |
