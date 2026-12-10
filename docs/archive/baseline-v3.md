# Baseline v3: four models on ten exams with the concise harness

> Archived on 10 December 2026: the full report of baseline v3, kept as it was written apart from the paths of its links. Its main results are on the [baselines page](../results/baseline.md#baseline-v3-the-concise-note).

Baseline v3 measures the four models of the harness work with the first harness, the concise modifier, and compares them with baseline v2, which had no harness. Each model answered every part of ten D-BAUG exams twice on 23 November 2026, and DeepSeek V4.1 Flash 1017 shown the figures graded the answers. Since the problems of the question database are still unreviewed drafts, the scores are preliminary.

## Setup

**Exams.** The ten civil engineering exams of the question database (dataset commit `f02fc50`, as in v2) have 241 parts. The physics exam of v2 is left out from v3 on, since it is not specific to civil engineering. 90 parts, from five exams, have no figure at all; the other 151 have figures in the question or in the solution, and for 41 of them the solution is itself a figure, mostly a drawing the part asks for.

**Models.** The four models of the harness work, all of which read images and were shown the question's figures:

| Model | Runs at | Parts answered |
|---|---|---|
| DeepSeek V4.1 Flash 1017 | RCP | 241 |
| Qwen 3.6 35B | RCP | 241 |
| Gemma 4 31B | CSCS | 241 |
| Apertus v1.5 70B | CSCS | 241 |

DeepSeek is the 1017 version of V4.1 Flash, the one the server offers since v2; v2 ran the earlier version.

**Harness.** The concise modifier ([concise.md](../harnesses.md#the-concise-note)) adds one paragraph to the system message: the time for the question is limited, an unfinished answer is lost, so the model should reason only as far as the question needs, check each result once and write its final answer as soon as it is confident. Otherwise each model answers as in v2, in one request.

**Limits.** As in v2: 48,000 tokens, reasoning included, or 590 seconds, whichever comes first (290 seconds for Gemma and Apertus, whose server ends their requests at five minutes). An answer cut off at either limit keeps what it wrote and is graded on it.

**Grading.** DeepSeek V4.1 Flash 1017, shown the figures of the question and of the solution, graded the 1,925 answers that arrived, with the grader prompt of v2; one of them got a valid grade only in a later grading pass, on 25 November. Three answers of DeepSeek never arrived (see below), which count 0. The grader is the newer version of the one we chose for v2 ([graders-v2.md](../results/graders.md)); it has not been checked against the reference grades itself.

**Score.** As in v2: the points earned as a share of the maximum, over every part and both runs, with 95% bootstrap intervals over the problems ([pipeline.md](../reference/commands.md#charts-of-the-models-analysispy)), which show how much a score depends on which problems are in the benchmark, not the variation between runs.

## What was measured

![Answers asked, written and graded per model](../results/figures/baseline-v3/coverage.png)

DeepSeek left 76 of its 482 answers empty, cut off at 590 seconds while it was still reasoning, and Qwen 8. Gemma and Apertus wrote out almost every answer. Three answers of DeepSeek never arrived: the server ended the stream of its run-2 answers to Hydraulik 4.b, 4.c and 4.d in the middle of the reasoning, three times each (see [the server](#the-server)).

## Score on the parts without figures

![Score of each model on the parts without figures](../results/figures/baseline-v3/overall.png)

On the 90 parts without figures, DeepSeek scores 90%, Qwen 82%, Gemma 62% and Apertus 55%. In the paired bootstrap DeepSeek is ahead of Qwen by 7.7 points (interval 2.1 to 13.6), and ahead of Gemma and Apertus by 28 and 35. As in v2, these parts come mostly from the easier exams.

## Where the points went

![Points earned and lost by each model](../results/figures/baseline-v3/points.png)

Over all 241 parts, Qwen earned 67% of the points and DeepSeek 64%. DeepSeek lost a quarter of the points (25%) to answers cut off before anything was written and only 11% to wrong answers; Qwen answered almost every part and lost 31% on wrong ones. Gemma (20%) and Apertus (18%) wrote out nearly every answer and lost most of their points on wrong ones.

## Parts with figures, kinds of answer and exams

![Score of each model on parts without and with figures](../results/figures/baseline-v3/figures.png)

On the 151 parts with figures, Qwen scores 63% and DeepSeek 58%, while Gemma and Apertus score 11% and 10%. On its written answers alone (the ring), DeepSeek scores 84%: its gap to Qwen there comes from the time limit, not from wrong answers.

![Score of each model per kind of answer](../results/figures/baseline-v3/types.png)

Every model scores lower on calculations than on written explanations. On the 34 drawings, which the models describe in words and the grader compares with the solution's figure, Qwen scores 55% and DeepSeek 44% (80% on what it wrote). The 22 multiple-choice parts have wide intervals.

![Score of each model per exam](../results/figures/baseline-v3/by_exam.png)

DeepSeek and Qwen score 86–95% on Hydrology and Geologie und Petrographie and 25–63% on Baustatik I and II, Stahlbeton and Grundbau, where DeepSeek left at least a quarter of its answers empty (hatched). Qwen is ahead on Hydraulik (91% against 76%), DeepSeek on Wasserbau (87% against 65%). Gemma and Apertus both score at most 14% on five of the ten exams.

## Run to run

| Model | No figures, run 1 | Run 2 | All parts, run 1 | Run 2 |
|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 89.6 | 90.6 | 61.4 | 66.0 |
| Qwen 3.6 35B | 84.7 | 80.1 | 67.4 | 65.9 |
| Gemma 4 31B | 71.0 | 53.4 | 22.4 | 17.3 |
| Apertus v1.5 70B | 54.5 | 56.2 | 18.2 | 18.7 |

DeepSeek's run 2 counts its three answers that never arrived as 0. Gemma again moved the most between runs: 18 points on the parts without figures, as in v2 (16), so a single run of Gemma says little.

## The concise harness against v2

![Score with the concise harness and without it](../results/figures/baseline-v3/concise_vs_v2.png)

The chart compares each run of v3 with each run of v2 on the 235 parts graded in all sixteen runs, the same parts for every model; six parts are left out because an answer or a grade is missing in one run. The difference is the mean of v3's two runs minus the mean of v2's, with its interval over the problems:

| Model | v2, run 1 | run 2 | v3, run 1 | run 2 | v3 − v2 | 95% interval |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 60.5 | 69.6 | 62.8 | 67.4 | −0.0 | −5.1 to +5.0 |
| Qwen 3.6 35B | 64.1 | 61.0 | 67.6 | 66.2 | +4.4 | +0.5 to +8.4 |
| Gemma 4 31B | 32.7 | 24.6 | 22.9 | 17.7 | −8.3 | −14.4 to −0.6 |
| Apertus v1.5 70B | 15.2 | 15.6 | 18.8 | 19.2 | +3.6 | +1.6 to +5.7 |

- **Qwen** scores more with concise: both runs of v3 are above both runs of v2, and its two runs are closer together (1.4 points apart against 3.1).
- **Apertus** scores more, and it is the clearest result: its runs differ by less than half a point within each baseline and by 3.6 points between them.
- **DeepSeek** is unchanged: both runs of v3 lie between the two runs of v2, which differ by 9 points. DeepSeek is also not quite the same model in the two baselines.
- **Gemma** scores less: both runs of v3 are below both runs of v2. Its runs differ by 5 to 8 points within each baseline, so the drop is larger than its run-to-run variation, but not by much.

![Change in score per exam with the concise harness](../results/figures/baseline-v3/concise_by_exam.png)

Per exam, Qwen gains most on Stahlbeton and Baustatik II (+11 and +10) and Apertus is higher by 2 to 9 points on eight of the ten exams and unchanged on the other two. Gemma is lower on seven exams, by up to 26 points on Wasserbau, and 52 points higher on Hydrology, where its v2 answers scored unusually low (25% and 35% against 82% in v3); without Hydrology its drop would be larger. Single cells rest on few problems and move a lot from run to run.

**What concise changed in the answers.** The answers became shorter, but the cut-offs did not become rarer. The table gives, per run on the 241 parts, the median length of the finished answers, their median completion tokens (reasoning included), and the answers cut off at the time limit:

| Model | Answer characters, v2 | v3 | Completion tokens, v2 | v3 | Cut off at the time limit, v2 | v3 |
|---|---|---|---|---|---|---|
| DeepSeek | 1,023 / 982 | 777 / 815 | 4,269 / 6,508 | 2,746 / 2,308 | 31 / 9 | 43 / 36 |
| Qwen | 2,428 / 2,430 | 1,875 / 1,943 | 8,612 / 8,190 | 7,277 / 8,402 | 0 / 2 | 1 / 7 |
| Gemma | 2,917 / 3,428 | 2,274 / 2,362 | 1,020 / 1,219 | 830 / 850 | 9 / 31 | 23 / 23 |
| Apertus | 2,130 / 2,131 | 1,756 / 1,499 | 704 / 546 | 464 / 404 | 3 / 15 | 30 / 42 |

Every model wrote answers a fifth to a third shorter, and DeepSeek reasoned 35 to 65% less on the parts it finished. But on the hardest parts DeepSeek still reasoned until the limit, more often than in v2: its server was slower than in v2's run 2 (next section). Apertus reached the limit far more often, 30 and 42 times against 3 and 15, with answers of about 60,000 characters it was still writing; why is not clear, and the server now also offers an `Apertus-v1.5-70B-fixed-nov23`, which suggests its deployment changed. Concise therefore helps the models that lost points on long answers (Qwen, Apertus) more than it cuts the time-outs it was written for.

Why Gemma does worse is not settled. Its broken answers are not more frequent than in v2: 15 and 10 answers that repeat a phrase until cut off, against 8 and 23, and its finished answers also score lower. One possible reason is that Gemma has no separate reasoning, so all its working is in the answer and shortening it removes steps; Apertus has no separate reasoning either and gained, so this is a hypothesis to check on answer pairs, not a finding.

## The server

| Model | Tokens per second, v2 | v3 |
|---|---|---|
| DeepSeek V4.1 Flash (1017 in v3) | 45 / 69 | 43 / 51 |
| Qwen 3.6 35B | 109 / 93 | 85 / 106 |
| Gemma 4 31B | 73 / 55 | 74 / 74 |
| Apertus v1.5 70B | 68 / 68 | 65 / 64 |

The median tokens written per second in the finished answers, per run. DeepSeek wrote about as fast as in v2's run 1 and slower than in its run 2, so in 590 seconds it could write less, which is part of why its time-outs did not drop. As in v2, the score on the parts with figures depends on how busy the server was.

RCP also ended streams in the middle of the reasoning, after about 250 to 560 seconds and without a finish reason, which the pipeline counts as a failed answer: 17 of DeepSeek's and Qwen's 482 answers in the first pass of run 1 and 46 in that of run 2, mostly on long parts. Each solve ran twice, and the second pass answered again what had failed; three answers of DeepSeek failed every time. Part of run 2's failures came from the Mac going to sleep during the run, after which its open connections were dead; they were answered again in the second pass.

## Limits

- **Drafts.** The problems are not reviewed yet, as in v2.
- **A time limit depends on the server.** DeepSeek's empty answers, a quarter of its points, depend on how fast RCP answered ([above](#the-server)).
- **The grader changed.** v3 is graded by DeepSeek V4.1 Flash 1017, v2 by the earlier V4.1 Flash, with the same prompt. Part by part, v3 differs from v2 about as much as v2's two runs differ from each other (0.56 against 0.48 points per part for Qwen, 0.33 against 0.27 for Apertus), so the change adds little noise, but it could shift every score a little. The new grader also grades its own answers, as in v2, and was not checked against reference grades.
- **DeepSeek changed too.** Its v3 row compares V4.1 Flash 1017 with concise against V4.1 Flash without it.
- **Two runs.** The differences between v3 and v2 rest on two runs of each, and Gemma's runs vary a lot.

## How to reproduce

The answers and grades come from [`runs/2026-11-23_v3_concise.sh`](../../runs/2026-11-23_v3_concise.sh) (run 1, then run 2 with `RUNS=2`). [`runs/rebuild_figures_v3.sh`](../../runs/rebuild_figures_v3.sh) rebuilds the report and every chart on this page from the saved grades, including the comparison with v2 by [`runs/2026-11-24_v3_vs_v2.py`](../../runs/2026-11-24_v3_vs_v2.py).
