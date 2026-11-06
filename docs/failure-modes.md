# Failure modes of baseline v2

After the first check-in, the third of our objectives was to find out where the models fail. This page looks at the answers of [baseline v2](benchmark-v2.md) from two sides: which kinds of questions the models get wrong, and in which way, either by running out of time before writing anything or by writing a wrong answer. An experiment that removes the figures then shows whether the models use them.

In short:

- The strong models lose more points by running out of time than by answering wrongly. Kimi K2.7 and GLM-5.3 Flash leave a fifth to a third of their answers empty, while Qwen 3.6 35B and the weaker models answer every part and lose their points on wrong answers.
- The parts that fail are calculations, drawings and parts with figures, mostly in the structural and geotechnical exams. Explanations and parts without figures are almost always answered, and mostly right.
- Without their figures, the models' written answers score 16 to 20 points lower, so the models do use them.

## Data

We used both runs of v2: eight models answered the 278 parts of eleven D-BAUG exams twice (gpt-oss-120b, which reads no images, only the 108 parts without figures), and DeepSeek V4.1 Flash shown the figures graded every answer. A model counts as strong when it scores at least 75% on the parts without figures, the only parts every model was given: DeepSeek V4.1 Flash, GLM-5.3 Flash, Qwen 3.6 35B, Kimi K2.7 and gpt-oss-120b. The other three are Apertus v1.5 70B, Apertus v1.5 8B and Gemma 4 31B.

Each part's points are either earned or lost in one of three ways: on a wrong or partial answer, on an empty answer, or on an answer that never came back or was not graded (under 1% of the points). An empty answer is one that came back without any text: 336 of the 339 empty answers were cut off at the time limit (590 seconds, or the server's own) before the model had written anything, 2 at the token limit of 48,000, and 1 came back empty. Answers cut off while the model was already writing are rare (1% of the strong models' answers) and count with the wrong or partial ones.

## How each model fails

![Points earned and lost by each model](figures/baseline-v2/points.png)

The chart, from the [benchmark page](benchmark-v2.md#where-the-points-went), splits each model's points into these parts. There are two ways of failing. Kimi and GLM rarely answer wrongly but run out of time: 32% and 22% of their answers are empty, which costs them 54% and 40% of the points, while only 4% and 3% of their answers are written and get less than half of the points. Qwen never runs out of time but writes more wrong answers (24% of its answers get less than half), and DeepSeek is in between. The weaker models answer every part, and 56% to 71% of their answers get less than half of the points.

Kimi's and GLM's few wrong answers do not mean that they are more accurate. They finish mostly the parts they can solve quickly, so their written answers are a selection of easier parts. The empty answers also depend on the server: Kimi runs at CSCS, which ends every request after ten minutes, and DeepSeek left 28 answers empty in the first run and 7 in the second as the server's load changed ([run to run](benchmark-v2.md#run-to-run)).

## Which questions fail

![How the answers earn and lose their points, by kind of part](figures/failure-modes/ways_types.png)

The chart splits the points by the kind of answer a part asks for and by its figures, for the strong models (left) and the others (right). The strong models earn 86% to 88% of the points of explanations and of parts without figures, and leave almost none of them empty. On calculations, drawings and parts with figures they lose more points to empty answers (28% to 42%) than to wrong ones (17% to 25%), and the parts whose solution is a figure, mostly drawings, are the hardest: a third of their points are earned. The other models answer every part and lose their points on wrong answers, 85% to 89% on calculations, drawings and parts with figures.

![How the strong models earn and lose their points, by exam](figures/failure-modes/ways_exams.png)

By exam, the strong models earn 92% to 95% of the points in Physics, Geologie and Hydrology, and lose almost none to empty answers. In Stahlbeton, Baustatik I and II and Grundbau they earn 25% to 43%, and lose 35% to 49% of the points to empty answers. On 6 of the 11 exams they lose more points to empty answers than to wrong ones.

The kinds of part overlap with the exams: the calculations, drawings and figures are concentrated in the structural and geotechnical exams. To separate them, we fitted a regression of the outcome on the features of a part with one term per model and one per exam, so that parts are compared within the same exam. Within an exam, figures in the question do not clearly lower the strong models' written answers (−6.1 points, 95% interval −13.3 to 1.4), but they make an empty answer more likely (+4.1 points, 0.9 to 7.8), as do a later part of a problem (+5.1, 1.9 to 8.8) and twice the points (+6.5, 3.9 to 9.7). Long, late and figure-based parts take the reasoning models longer, so they run into the time limit.

Only three parts are failed by every strong model that wrote an answer: Stahlbeton Beispiel-Prüfung 5 3.b, Wasserbau HS 2024 1.2 and Verkehrsplanung FS 2020 5.d. Since the problems are unreviewed drafts, these three should be checked in the database before they are read as model failures.

## Do the models use the figures?

In v2 the models that read images were shown the figures, so the scores cannot tell whether they used them. We had DeepSeek V4.1 Flash and Qwen 3.6 35B answer the 164 parts with figures in the question again, twice, without the figures and without anything in their place; everything else was as in v2, including the grader, which was shown the figures.

| Model | Run | Score with the figures | Without | Written answers with | Without |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 1 | 54.1% | 41.7% | 71.1% | 53.4% |
| DeepSeek V4.1 Flash | 2 | 66.0% | 42.5% | 70.0% | 55.0% |
| Qwen 3.6 35B | 1 | 60.5% | 40.2% | 60.5% | 40.2% |
| Qwen 3.6 35B | 2 | 56.5% | 39.0% | 57.0% | 39.0% |

Without the figures, the written answers score 16 to 20 points lower. Qwen never ran out of time, so its drop is the clearest measure; DeepSeek's empty answers changed with the server's load, so its written answers are the better comparison. Per part, 60 of the 164 parts lose 20 points or more without their figures, against 18 that the difference between the two runs of v2 alone would give, and 95 score about the same because their text says enough. About a third of the parts with figures therefore need them.

## How far to trust this

- **Run to run.** 72% of the strong models' failed answers are on parts they failed in both runs. The failure rate of one run is therefore reliable, but whether a single part counts as failed varies from run to run.
- **The grader.** DeepSeek shown the figures gives about 3% of the part fewer points than the reference grades, mostly by not crediting a result carried forward or a correct method other than the official one ([check of the graders](graders-v2.md#check-against-reference-grades)). Some of the wrong answers above are therefore partly the grader's.
- **The time limit.** The empty answers measure the models together with the time limit and the server. With a longer limit, Kimi and GLM would answer more parts, and some of their empty answers would become wrong ones.

## Limits and possible improvements

- **Unreviewed drafts.** The problems of the database are not reviewed yet, and some parts need a value from an earlier part that their text does not give ([graders-v2.md](graders-v2.md#limits-and-possible-improvements)).
- **Two models in the ablation.** The ablation used two of the strong models; the others may depend on the figures more or less.
- **One time limit.** Running the parts that were left empty again with a longer limit, or on a server without one, would show how much of the empty answers comes from the models' speed and how much from parts they cannot solve.

## How to reproduce

`uv run python failures.py results/v2/_reports/11-exams --grader "DeepSeek V4.1 Flash with figures"` computes every table on this page from the saved grades and draws the two charts into the report's `failures/` folder. The ablation is in [`runs/2026-11-05_ablation.sh`](../runs/2026-11-05_ablation.sh) (results in `results/ablation/`), and [`runs/2026-11-06_ablation_parts.py`](../runs/2026-11-06_ablation_parts.py) compares it with v2 part by part. [`runs/rebuild_figures.sh`](../runs/rebuild_figures.sh) rebuilds the charts and copies them into `docs/figures/`.

## Appendix: other results of the grades

`failures.py` also writes these tables, which add detail to the results above:

- **Where on the rubric** (`rubric.csv`). When a strong model loses points on a written answer, it usually gets part of it right: 21% of these answers get nothing right, against 67% for the other models, and 32% lose the first step of the rubric and more.
- **Within a problem** (`chain.csv`). After a failed part, a strong model fails the next part of the same problem 28% of the time, against 14% after a passed part, which more likely reflects how hard the problem is than a mistake carried from one answer to the next, since each part is sent on its own.
- **Features of a part** (`factors.csv`). The full regression behind the paragraph above, across and within the exams, for the strong and the other models.
