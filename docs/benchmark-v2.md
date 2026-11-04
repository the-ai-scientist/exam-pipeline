# Baseline v2: eight models on eleven D-BAUG exams

Baseline v2 is our current benchmark of the models. Eight open models answered every part of eleven D-BAUG exams twice on 1 November 2026, and DeepSeek V4.1 Flash shown the figures graded the answers. Since the problems of the question database are still unreviewed drafts, the scores are preliminary.

## Setup

**Exams.** The eleven exams of the question database (dataset commit `f02fc50`) have 278 parts. 108 parts, from six exams, have no figure at all; the other 170 have figures in the question or in the solution, and for 43 of them the solution is itself a figure, mostly a drawing the part asks for.

**Models.** All models run on the Swiss AI server, either at CSCS or at EPFL's RCP. Seven of them read images and were shown the question's figures; gpt-oss-120b reads no images and answered only the 108 parts without figures.

| Model | Runs at | Parts answered |
|---|---|---|
| DeepSeek V4.1 Flash | RCP | 278 |
| GLM-5.3 Flash | RCP | 278 |
| Qwen 3.6 35B | RCP | 278 |
| gpt-oss-120b | RCP | 108 (no images) |
| Kimi K2.7 | CSCS | 278 |
| Gemma 4 31B | CSCS | 278 |
| Apertus v1.5 70B | CSCS | 278 |
| Apertus v1.5 8B | CSCS | 278 |

**Limits.** Each answer could use 48,000 tokens, reasoning included, or 590 seconds, whichever came first (290 seconds for Gemma and the two Apertus models, since CSCS ended the requests of Gemma and Apertus 70B at five minutes). An answer cut off at either limit keeps what it wrote and is graded on it. [The history](history.md) explains how we chose these limits.

**Grading.** DeepSeek V4.1 Flash, shown the figures of the question and of the solution, graded 4,105 of the 4,108 answers per rubric criterion; the 3 it failed on are left out of the scores. We chose it after comparing six graders ([graders-v2.md](graders-v2.md)).

**Score.** A score is the points earned as a share of the maximum, over every part a model was given and both runs. An answer cut off before the model wrote anything counts 0. The intervals are 95% bootstrap intervals over the problems ([pipeline.md](pipeline.md#charts-of-the-models-analysispy)); they show how much a score depends on which problems are in the benchmark, not the variation between runs.

## What was measured

![What was measured](figures/baseline-v2/coverage.png)

The table counts, per model, the answers written out, those cut off before anything was written, and those the grader failed on. Every request returned an answer, but Kimi K2.7 left 179 of its 556 answers empty and GLM-5.3 Flash 122, almost all because they reached the time limit while still reasoning on parts with figures. DeepSeek left 35 empty, and the other models almost none.

## Score on the parts without figures

![Score on the parts without figures](figures/baseline-v2/overall.png)

The chart shows each model's score on the 108 parts without figures, the only parts every model was given. DeepSeek V4.1 Flash (94%), GLM-5.3 Flash (89%), Qwen 3.6 35B (88%), Kimi K2.7 (86%) and gpt-oss-120b (83%) are close together, far ahead of Apertus v1.5 70B (50%), Apertus v1.5 8B (43%) and Gemma 4 31B (37%). In the paired bootstrap, DeepSeek is ahead of every model except GLM-5.3 Flash, whose difference of 4.9 points has an interval from −0.4 to 10.4. These parts come mostly from the easier exams, so they separate the weak models from the strong ones better than the strong ones from each other.

## Where the points went

![Where the points went](figures/baseline-v2/points.png)

The chart splits the maximum points of all 278 parts into the points earned, those lost on wrong or partial answers, and those lost on answers cut off before anything was written. DeepSeek earned 67% of the points and Qwen 64%; Qwen answered almost every part and lost 35% on wrong answers. GLM-5.3 Flash and Kimi lost more points to empty answers (40% and 54%) than to wrong ones. Apertus and Gemma wrote out nearly every answer, and lost most of their points on wrong ones.

## Parts with figures

![Without and with figures](figures/baseline-v2/figures.png)

The chart compares the score on the parts without figures with the score on the 170 parts with figures in the question or the solution. On the parts with figures, DeepSeek (60%) and Qwen (59%) lead, GLM-5.3 Flash scores 46% and Kimi 29%. On their written answers alone (the rings), GLM-5.3 Flash and Kimi score 90% and 85%, so most of their drop comes from the time limit rather than from wrong answers. The parts with figures also come mostly from the calculation-heavy engineering exams, so the gap is not only an effect of the figures.

![Score per kind of answer](figures/baseline-v2/types.png)

The chart shows the score per kind of answer. Every model scores lower on calculations than on written explanations, and the 28 multiple-choice parts have wide intervals. On the 36 parts that ask for a drawing (32 of them with a figure as solution), which the models describe in words and the grader compares with the solution's figure, DeepSeek scores 52% and Qwen 48%, and the other models are far behind.

![Score per exam](figures/baseline-v2/by_exam.png)

The chart shows each model's score per exam, with the exams sorted by their mean score. DeepSeek, GLM-5.3 Flash, Qwen and Kimi score above 90% on Geologie und Petrographie, Hydrology and Physics, while on Baustatik I and II, Stahlbeton and Grundbau even the best model stays below 60%. On those exams Kimi and GLM-5.3 Flash, and DeepSeek on Baustatik I and II, left many answers empty (hatched cells), and the two Apertus models score at most 15%.

## Run to run

Each model answered every part twice. The score on the 108 parts without figures changed by 1 to 4 points between the runs for most models, but the scores over all parts moved more:

| Model | No figures, run 1 | Run 2 | All parts, run 1 | Run 2 |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 95.5 | 92.4 | 62.8 | 71.6 |
| GLM-5.3 Flash | 89.9 | 88.2 | 57.3 | 52.2 |
| Qwen 3.6 35B | 86.8 | 88.2 | 65.7 | 62.8 |
| Kimi K2.7 | 83.8 | 87.4 | 42.1 | 38.6 |
| gpt-oss-120b | 82.1 | 83.8 | – | – |
| Apertus v1.5 70B | 49.9 | 51.0 | 15.7 | 16.4 |
| Apertus v1.5 8B | 38.7 | 46.8 | 13.7 | 15.8 |
| Gemma 4 31B | 44.8 | 28.6 | 32.1 | 25.1 |

DeepSeek scored 9 points more in run 2, where 9 of its answers reached the time limit against 31 in run 1, presumably because the server was less loaded. Gemma's score on the parts without figures fell from 45% to 29%: more of its answers were cut off at 290 seconds in run 2 (25 against 16), and its finished answers also scored lower (38% against 52%). We do not know why, so Gemma's place below the Apertus models should not be over-read; in run 1 it was between them.

## Limits

- **Drafts.** The problems are not reviewed yet, and two parts need a value from an earlier part that their text does not give ([graders-v2.md](graders-v2.md#limits-and-possible-improvements)).
- **A time limit depends on the server.** On the parts with figures, v2 partly measures how fast Kimi and GLM-5.3 Flash ran that night. A token budget without a time limit would give the same result on any server, but CSCS ends its requests after ten minutes without keeping the text.
- **One grader.** On answers drawn at random, DeepSeek with figures gives about 3% of the part's maximum points fewer than the reference grades, and more on the hardest answers, so the scores are slightly conservative. DeepSeek V4.1 Flash also grades its own answers, but gives them slightly less than the graders from other families do (−0.8% of the part).
- **Each part on its own.** A model does not see its own answer to an earlier part, and a drawing is answered in words.
- **No harness.** Each model answers once, without tools or checking its own work.

## How to reproduce

The answers come from [`runs/2026-11-02_v2.sh`](../runs/2026-11-02_v2.sh), the grades of run 1 from the DeepSeek pass in [`runs/2026-11-02_graders.sh`](../runs/2026-11-02_graders.sh) and those of run 2 from [`runs/2026-11-04_run2_grades.sh`](../runs/2026-11-04_run2_grades.sh). [`runs/rebuild_figures.sh`](../runs/rebuild_figures.sh) rebuilds the report and every chart on this page from the saved grades.
