# First baseline: the night run of 23 and 24 October 2026

> Archived on 4 November 2026: the report of the first baseline, kept as it was written. It was replaced by [baseline v2](../../results/benchmark-v2.md); its results now live in `results/v1/`.

This page describes the first run of the pipeline over the whole question database, which serves as baseline v1 for the second objective of the project: each model answers every part with a plain prompt and no tools, and a grader model scores the answers. The problems were still unreviewed drafts and the grader has not been checked by hand yet, so the results are preliminary. The charts were drawn by `analysis.py` from the report in `results/_reports/11-exams_no-solution-figures/`.

## Setup

The question database held eleven D-BAUG exams with 278 parts, a part being one sub-question with its own points (dataset commit `f02fc50`). Each part was sent in its own request, with the exam's instructions, the problem's introduction, the question and its points, and the question's figures as images. Every model answered every part twice, with a limit of 16,000 tokens per answer including the model's reasoning and no temperature set (prompt version `2026-10-23.1`; the run script is [`runs/2026-10-23_night.sh`](../../../runs/2026-10-23_night.sh)).

Eight models were given the figures: Kimi K2.7, Apertus v1.5 70B and 8B and Gemma 4 31B, which CSCS runs, and DeepSeek V4.1 Flash, GLM-5.3 Flash and Qwen 3.6 35B, which EPFL's RCP runs and which received only the questions. gpt-oss-120b reads no images, so it was given only the 108 parts without any figure. Qwen 3.5 397B was left out after needing five to seven minutes per answer in a trial.

Nemotron 3 Super graded the answers, one score per rubric criterion from the scores the criterion allows. It does not read images, so the 43 parts whose official solution is a figure, 32 of which ask for a drawing, are not graded yet. The Swiss AI server accepts 15 requests per minute per user and ends every request after ten minutes; the run therefore sent one request every 4.6 seconds and took about twelve hours for both runs.

Every part a model was given counts in its score, in both runs: an answer cut off at the token limit before anything was written, or never received because the server ended the request, scores 0. A score is the points earned as a share of the maximum. Its 95% interval comes from drawing the problems again with replacement 2,000 times, so it shows how much the score depends on which problems happen to be in the database, not the error of the grader or the variation between runs.

## What was measured

![What was measured](figures/baseline-v1/coverage.png)

Of the 470 answers asked of each model that was given the figures, the two Apertus models wrote out all of them and Gemma all but one. DeepSeek, Qwen 3.6 and GLM Flash used all 16,000 tokens reasoning without writing anything on 113, 114 and 133 answers, and 104 of Kimi's requests were ended by the server after ten minutes while it was still reasoning.

## Results

### Parts without figures

These 108 parts are the only ones every model was given and answered, which makes them the fair comparison. They come from six of the eleven exams and are mostly the easier parts: Baustatik I and II, Grundbau, Hydraulik and Stahlbeton have none.

| Model | Score | 95% interval |
|---|---|---|
| DeepSeek V4.1 Flash | 87.9 % | 81.1–94.7 |
| Qwen 3.6 35B | 86.1 % | 79.7–92.3 |
| Kimi K2.7 | 85.9 % | 80.2–91.2 |
| GLM-5.3 Flash | 84.4 % | 77.2–91.6 |
| gpt-oss-120b | 80.5 % | 74.9–86.2 |
| Gemma 4 31B | 64.8 % | 53.7–74.9 |
| Apertus v1.5 70B | 48.0 % | 40.6–56.7 |
| Apertus v1.5 8B | 41.2 % | 33.9–50.1 |

![Score on the parts without figures](figures/baseline-v1/overall.png)

The first four models cannot be told apart: in the paired bootstrap, the difference of each to DeepSeek has an interval that includes 0 (Qwen +1.8, Kimi +2.0, GLM Flash +3.5 points). DeepSeek is ahead of gpt-oss-120b by 7.4 points (1.7 to 13.1), of Gemma by 23 points, and of the two Apertus models by 40 and 47 points.

### All gradable parts

| Model | Score on 235 parts | Score of the written answers | Answers cut off | Answers never received |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 49.2 % | 88 % | 113 of 470 | 0 |
| Qwen 3.6 35B | 46.0 % | 80 % | 114 | 0 |
| Kimi K2.7 | 49.5 % | 88 % | 9 | 104 |
| GLM-5.3 Flash | 45.0 % | 92 % | 133 | 0 |
| Gemma 4 31B | 35.7 % | 36 % | 1 | 0 |
| Apertus v1.5 70B | 20.4 % | 20 % | 0 | 0 |
| Apertus v1.5 8B | 17.2 % | 17 % | 0 | 0 |

![Where the points went](figures/baseline-v1/points.png)

The chart splits each model's maximum points into the points it earned, those lost on wrong or partial answers, and those lost on answers that never came. For the four strongest models, between 42 and 51% of the points went to answers that were cut off or never received, and only 4 to 12% to wrong answers. Gemma and the two Apertus models lost almost all their missing points on wrong answers.

### Without and with figures

![Without and with figures in the question](figures/baseline-v1/figures.png)

On the parts with figures in the question, the four strongest models scored 32 to 37%, against 84 to 88% without figures. Their written answers, however, scored 74 to 95% on the parts with figures as well, so for them the drop comes from the answers that were cut off or never received, which were almost all on these parts. Gemma (65% without figures, 26% with) and the Apertus models (48 and 41% without, 11 and 9% with) dropped on figures with every answer written out, but the parts with figures come mostly from the calculation-heavy engineering exams, so this drop mixes the effect of the figures with that of the subject.

### Kinds of answer

![Score per kind of answer](figures/baseline-v1/types.png)

Calculations were the weakest kind for every model, from 9% for the Apertus models to about 40% for DeepSeek and Kimi, while the written answers of the strongest models scored 76 to 92% on them. Written explanations scored 35 to 72%. The 27 multiple-choice parts give intervals too wide to compare most models.

### Exams

![Score per exam](figures/baseline-v1/by_exam.png)

Geologie, Hydrology and Physics were the easiest exams for the strongest models, with 85 to 97%, followed by Verkehrsplanung. Baustatik I and II, Grundbau, Stahlbeton and Wasserbau were the hardest for every model, and on most of them at least a quarter of the reasoning models' answers never came (hatched cells). Sixteen parts got no point from any model in either run; all have figures and half of them are in Baustatik II.

### Run to run

Between the two runs, the total of most models changed by about a point and DeepSeek's by about four, which came from the number of answers it left empty. Between 10 and 37% of the parts got different points in the two runs, depending on the model. Differences of a few points between models are therefore within the noise of two runs.

## Conclusions

The four strongest models, DeepSeek V4.1 Flash, Qwen 3.6, Kimi K2.7 and GLM-5.3 Flash, form one group on the parts without figures, followed by gpt-oss-120b, Gemma 4 and the two Apertus models with clear gaps between them. On the whole database, the scores of the strongest models are shaped as much by two limits of the setup as by the models: the token limit, at which three reasoning models stopped before writing on a quarter of their answers, mostly long calculations with figures, and the server's ten-minute limit, which Kimi reached on 104 answers. Their written answers stayed strong on the parts with figures, so the results do not show yet that figures themselves are the difficulty for these models. The engineering exams with long hand calculations are the hardest part of the benchmark for every model.

## Limits of these results

- The problems are unreviewed drafts, so some low scores may come from errors in the problems, such as the sixteen parts no model scored on.
- The grader has not been checked against hand grading, does not see the question's figures, and is the only grader so far.
- The 43 parts whose solution is a figure, most of them drawings, are not graded, so the scores are not exam grades.
- The token limit of 16,000 is low for the reasoning models, and the server's ten-minute limit depends on its load.
- With two runs, differences of a few points are not meaningful.
- The high scores in Geologie, Hydrology and Physics could partly come from exams the models have seen; the overlap of answers with the official solutions has not been checked yet.

## Next steps

1. Choose the token limit of baseline v2 with the pilot in [`runs/2026-10-24_budget_pilot.sh`](../../../runs/2026-10-24_budget_pilot.sh): 15 previously empty parts each for DeepSeek, Qwen 3.6 and GLM Flash at 32,000 and 48,000 tokens, and 10 of Kimi's parts at two requests at a time. The same 15 parts are also answered at 16,000 tokens without the figures, which shows whether the figures or the length of the calculations make the models reason until the limit.
2. Run baseline v2 in a new results folder, with the three reasoning models on all parts at the chosen limit; retry Kimi's parts at low load and score what still fails as 0; ask CSCS whether the ten-minute limit can be raised.
3. Check the grader: grade a stratified sample of answers by hand, let GLM-5.3 grade it as a second grader, and grade it twice with Nemotron to separate grader noise from run-to-run variation.
4. Make the 43 parts with solution figures gradable, through text descriptions of the solution figures that Kimi drafts and Théo checks.
5. Review the drafts with Théo, starting with the sixteen parts no model scored on.
6. Separate the effect of the figures from that of the subject by answering the parts with figures once without images, and sort a sample of wrong answers into kinds of error.
7. Add the first tool of the harness, a Python sandbox for calculations, since calculations are where the models lose most.
