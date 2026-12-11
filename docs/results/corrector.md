# The corrector

The [corrector](../harnesses.md#the-corrector) addresses wrong answers rather than missing ones. This page asks whether a second agent that checks the first answer raises the scores once the timeouts are handled by the continuation. With the corrector, a proposer answers the question, then a corrector checks that answer and writes the final answer. Théo compared it with a single request on 8 and 9 December, both with the timeout continuation. The two configurations ran at the same time, so the server's throughput was the same for both. An earlier run in November, without the continuation and against a baseline from another night, is summarised [at the end](#the-first-run-in-november).

**In short.** With the continuation almost every answer of DeepSeek and Qwen finishes, so the difference between the configurations measures what the corrector adds rather than what it recovers from timeouts. The corrector raises DeepSeek's score by 3.0 pp (from 82.9% to 85.9%, 95% CI +0.9 to +5.2) and Apertus's by 1.2 pp (+0.1 to +2.4), both statistically significant and both positive in each of the three runs. Qwen gains 1.5 pp, but one of its three runs went the other way and the interval includes zero. Gemma's score drops by 3.0 pp, which is not statistically significant either, and its server garbles whole exams at a time in both configurations, which confounds the comparison. The corrector takes about twice as long per answer for DeepSeek and Qwen, about three times as long for Apertus and about four times for Gemma.

## Setup

The benchmark is the one of every other harness experiment ([benchmark.md](../benchmark.md)): the 241 questions of the ten exams (832.5 points), the four models given the question's figures, 48,000 tokens and 590 seconds per request (290 for Gemma and Apertus), and DeepSeek V4.1 Flash, given the figures, as grader.

| Configuration | What it sends |
|---|---|
| bare + continue | one request per question, continued once if it times out |
| correct + continue | a proposer with the same messages as the bare configuration, then a corrector; each agent has its own full budget and its own continuation |

Each launch of [`runs/2026-12-08_correct_continue.sh`](../../runs/2026-12-08_correct_continue.sh) ran one run of both configurations, in parallel streams at 12 requests a minute in total: runs 1 and 3 in the nights of 8 and 9 December, run 2 during the day of 8 December.

All 5,784 answers (4 models, 2 configurations, 3 runs, 241 questions) were written and graded. Five of them are empty and count 0: three of DeepSeek's, which reasoned through all 48,000 tokens without writing an answer, and two of Gemma's, which stopped without writing anything.

A difference is the mean of the corrector's three runs minus the mean of the bare configuration's three runs, in percentage points (pp), with a 95% confidence interval from a paired bootstrap over the 86 problems. The pairing is by question: both configurations answer the same questions, but each with its own responses, so unlike in the [continuation](continuation.md) and [combined](combined.md) experiments, the difference also contains the variability of the first request. The interval shows how much the difference depends on which problems are in the benchmark, and the three runs show how much it varies between runs. We call a difference statistically significant when its interval excludes zero ([details](../benchmark.md#scores-and-statistics)).

## Scores

![Score with the corrector and with a single request, both with the continuation](figures/correct-continue/correct_vs_bare.png)

<sub><i>Each dot is one run, and where two runs score almost the same their dots overlap. The line spans a model's three runs: grey for a single request, blue for the corrector. On the right, the difference of the means and its 95% confidence interval.</i></sub>

| Model | Bare, runs 1 / 2 / 3 | Corrector, runs 1 / 2 / 3 | Difference per run | Mean, bare → corrector | Difference (pp) | 95% CI |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 82.3 / 83.6 / 82.9 | 85.4 / 85.2 / 87.1 | +3.1 / +1.6 / +4.2 | 82.9 → 85.9 | +3.0 | +0.9 to +5.2 |
| Qwen 3.6 35B | 65.6 / 64.8 / 68.9 | 68.0 / 68.2 / 67.4 | +2.4 / +3.4 / −1.4 | 66.4 → 67.9 | +1.5 | −0.9 to +4.0 |
| Gemma 4 31B | 27.2 / 35.5 / 30.6 | 20.5 / 34.7 / 29.2 | −6.6 / −0.8 / −1.4 | 31.1 → 28.1 | −3.0 | −8.0 to +2.1 |
| Apertus v1.5 70B | 17.4 / 18.4 / 19.3 | 19.7 / 18.8 / 20.2 | +2.3 / +0.4 / +0.8 | 18.4 → 19.5 | +1.2 | +0.1 to +2.4 |

<sub><i>Score in % of the maximum points over the 241 questions.</i></sub>

DeepSeek scores higher with the corrector in every run, by 1.6 to 4.2 pp, and Apertus by about 1 pp. Qwen gained 2.4 and 3.4 pp in the first two runs and lost 1.4 pp in the third, the run in which its bare configuration scored best. Gemma's runs differ by up to 14 pp within one configuration, which is more than the difference between the configurations ([below](#gemmas-server)).

![Change in score per exam with the corrector](figures/correct-continue/correct_by_exam.png)

<sub><i>Mean of the corrector's three runs minus the mean of the bare configuration's, in % of the exam's maximum points. Blue cells are higher with the corrector, red cells lower.</i></sub>

DeepSeek gains most on Baustatik II (+10), Geodätische Messtechnik (+6) and Baustatik I (+5), and loses only on Verkehrsplanung (−3), where Qwen loses too (−4). Gemma's column goes from +28 on Hydrology to −15 on Wasserbau, which reflects its server rather than the corrector. Seven of the exams have only three to five problems, so their cells vary a lot from run to run.

## What the corrector adds

The continuation finishes timed-out answers in both configurations, so the difference should come from the corrector's checking rather than from more answers being finished. To test this, the table keeps only the answers for which both the bare answer and the proposal finished on their own, without timing out and without repeating themselves.

| Model | Answers kept (of 723) | Bare | Corrector | Difference (pp) | 95% CI |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 719 | 83.6 | 86.5 | +2.9 | +0.8 to +5.0 |
| Qwen 3.6 35B | 723 | 66.4 | 67.9 | +1.5 | −0.8 to +4.0 |
| Gemma 4 31B | 638 | 32.5 | 27.9 | −4.6 | −10.0 to +0.6 |
| Apertus v1.5 70B | 707 | 18.7 | 19.8 | +1.1 | 0.0 to +2.3 |

For DeepSeek, Qwen and Apertus these are almost all the answers, and the differences hardly change. DeepSeek's +2.9 pp matches the +2.8 pp that the November run measured for the corrector alone. Which answers are kept depends on how the answers ended, which the configuration can itself affect, so these intervals are only a guide.

The next table shows how the answers ended, summed over the three runs.

| Model | Bare: continued | Corrector configuration: continued | Proposal used as final answer | Corrector timed out | Corrector repeating |
|---|---|---|---|---|---|
| DeepSeek | 49 | 69 | 5 | 0 | 0 |
| Qwen | 16 | 27 | 0 | 0 | 0 |
| Gemma | 71 | 206 | 98 | 82 | 78 |
| Apertus | 35 | 64 | 9 | 9 | 0 |

<sub><i>Out of 723 answers per model and configuration. "Continued" counts the answers in which at least one request timed out and was continued. "Proposal used as final answer" counts the answers whose correction could not be used, so the proposal was graded instead.</i></sub>

Every model needed more continuations in run 2, which ran during the day on slower servers. The correctors of DeepSeek and Qwen never time out for good and never repeat themselves, so their proposal is almost never used as the final answer. Gemma's corrector times out or repeats itself in 160 of its 723 answers, between 12% and 29% depending on the run.

## Gemma's server

Gemma's replies are often garbled in both configurations: they start with or drift into fragments such as `ownload ownload ownload`, characters of other scripts or HTML entities. The questions are answered roughly exam by exam, so a period when the server garbles its output affects most of one exam in one configuration and run. On Hydrology, Gemma's bare runs score 1.6%, 5.6% and 50.0% and its corrector runs 47.6%, 18.1% and 74.2%, while in the concise-prompt experiment (v3) it scored 89.5% and 74.6% there. On Wasserbau the dip falls on the corrector instead, with 36%, 44% and 48% for the bare runs against 14%, 46% and 21%.

Gemma's per-exam changes and its overall −3.0 pp therefore mostly reflect when the server garbled answers in each configuration. In the [combined experiment](combined.md), where both configurations share the same initial model responses, the corrector raised Gemma's score by 6.6 pp. A pilot found no sampling setting that made the garbling rarer ([runs/README.md](../../runs/README.md)), so it most likely comes from the server's deployment ([rag.md](rag.md#gemmas-garbled-answers)).

## Cost

| Model | Median seconds per answer, bare (runs 1 / 2 / 3) | Corrector | Median answer length in characters, bare | Corrector |
|---|---|---|---|---|
| DeepSeek | 86 / 96 / 89 | 152 / 233 / 190 | 1,032 / 1,128 / 1,076 | 1,236 / 1,235 / 1,247 |
| Qwen | 107 / 107 / 99 | 192 / 215 / 167 | 2,504 / 2,478 / 2,504 | 2,630 / 2,746 / 2,745 |
| Gemma | 21 / 29 / 19 | 96 / 112 / 66 | 3,335 / 3,379 / 3,300 | 3,893 / 3,411 / 3,411 |
| Apertus | 10 / 12 / 9 | 28 / 32 / 25 | 2,326 / 2,228 / 1,985 | 3,056 / 2,937 / 2,925 |

The corrector makes two requests per answer, plus their continuations. One night of both configurations took about five and a half hours of answering and three hours of grading.

## The first run in November

The corrector was first tried on 24 November, before the continuation was a harness component, with an earlier version of the strategy and the concise note in both agents. It was compared with the concise answers of [the concise-prompt experiment](baseline.md#the-concise-prompt-experiment-v3), which had run the night before, on the 235 questions graded in all runs.

| Model | Concise, runs 1 / 2 | Corrector, runs 1 / 2 | Difference (pp) | 95% CI |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 63.1 / 67.3 | 72.8 / 77.0 | +9.7 | +5.7 to +13.7 |
| Qwen 3.6 35B | 66.9 / 65.4 | 67.1 / 68.2 | +1.5 | −1.3 to +3.8 |
| Gemma 4 31B | 23.1 / 17.8 | 19.3 / 28.3 | +3.4 | −3.1 to +8.6 |
| Apertus v1.5 70B | 18.4 / 18.9 | 19.2 / 19.4 | +0.7 | −1.7 to +3.3 |

DeepSeek's gain of 9.7 pp looked large, but 136 of its 170 additional rubric points came from answers that the concise run had left empty and that the proposer finished. The proposer sends the same messages as a concise answer, so this gain came from the server: RCP was faster that night, and DeepSeek wrote 49 and 58 tokens per second in its finished proposals against 42 and 50 in the concise answers. On the answers for which both the concise answer and the proposal had finished, the corrector added 2.8 pp for DeepSeek (+0.9 to +4.8), and less than 1 pp for Qwen and Apertus, with intervals that include zero. Gemma's server garbled much of run 1, and 110 of its 241 answers in that run fell back on the proposal.

This run led to the two choices behind the December comparison. The time limit decided DeepSeek's score more than any correction did, which the continuation addresses, and a harness has to be compared with its baseline in the same night.

## Against the other experiments

| Configuration | Nights | Runs | DeepSeek | Qwen | Gemma | Apertus |
|---|---|---|---|---|---|---|
| bare + concise ([concise-prompt experiment](baseline.md#the-concise-prompt-experiment-v3)) | 23 Nov | 2 | 64.3 | 66.7 | 19.8 | 18.5 |
| correct + concise ([November run](#the-first-run-in-november)) | 24 Nov | 2 | 74.6 | 67.7 | 24.1 | 19.0 |
| bare + continue ([RAG run](rag.md)) | 27–29 Nov | 5 | 83.7 | 66.3 | 27.5 | 17.7 |
| bare + continue + RAG ([RAG run](rag.md)) | 27–29 Nov | 5 | 86.4 | 69.0 | 28.9 | 21.0 |
| bare + continue (this page) | 8–9 Dec | 3 | 82.9 | 66.4 | 31.1 | 18.4 |
| correct + continue (this page) | 8–9 Dec | 3 | 85.9 | 67.9 | 28.1 | 19.5 |

<sub><i>Score in % of the maximum points over the 241 questions, mean over the runs. Only rows from the same nights can be compared directly, because the server's throughput changed from night to night.</i></sub>

The continuation is the largest change for DeepSeek: about 19 pp over the concise note, measured on different nights, because it finishes the answers that DeepSeek used to leave empty at the time limit. Qwen and Apertus barely change. Gemma scores 8 to 11 pp more than in v3, but the continuation hardly changed its score on 14 November, and it had scored lower in v3 than in v2 ([baseline.md](baseline.md#the-concise-prompt-experiment-v3)). The bare configuration of this page agrees with that of the RAG run within 1 pp, ten days apart, for every model but Gemma (31.1 against 27.5). In their own experiments, the corrector and RAG each change DeepSeek's and Qwen's scores by +1.5 to +3 pp, of which the corrector's gain for DeepSeek and RAG's gain for Qwen are statistically significant. The [combined experiment](combined.md) measures the two components together.

## Limits

- **Unreviewed problems.** The converted problems have not been checked against the original exams yet ([benchmark.md](../benchmark.md#limits)).
- **Three runs.** Qwen's difference changed sign in one of them, so more runs would be needed to tell whether its +1.5 pp is a real effect.
- **Run 2** ran during the day, with many server errors, and 28 of its answers were only obtained hours later. Both configurations were affected alike, and its differences are in line with those of runs 1 and 3.
- **The grader** is DeepSeek, which also grades its own answers ([benchmark.md](../benchmark.md#the-grader)).
- **Tables without a script.** The answers that finished on their own, how the answers ended and Gemma's per-exam scores were computed from the answer and grade files, not by a script in the repository.

## How to reproduce

The answers and grades come from [`runs/2026-12-08_correct_continue.sh`](../../runs/2026-12-08_correct_continue.sh) with `RUN=1`, `2` and `3`, and are written to `results/correct-continue`, which is not in the repository. [`runs/rebuild_figures_v3.sh`](../../runs/rebuild_figures_v3.sh) rebuilds both reports, draws the charts and runs the comparison in [`runs/2026-12-09_correct_continue.py`](../../runs/2026-12-09_correct_continue.py). The standard report charts of the corrector's runs (answers per model, scores by question type, with and without figures, and by exam) are in [figures/correct-continue/](figures/correct-continue/).
