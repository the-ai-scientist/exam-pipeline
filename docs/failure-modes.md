# Failure modes of baseline v2

After the first check-in, one of our objectives was to understand where the models fail. On this page we look at the answers of [baseline v2](benchmark-v2.md) from two sides: which kinds of questions the models get wrong, and how they get them wrong, either by running out of time before writing anything or by writing an answer that is wrong. We also ran a small experiment in which two models answered the parts with figures without seeing them, to find out whether they actually use the figures.

The main results are the following:

- Two of the five strong models, Kimi K2.7 and GLM-5.3 Flash, lose more points by running out of time than by answering wrongly: they leave between a fifth and a third of their answers empty. Qwen 3.6 35B and the weaker models answer almost every part and lose their points on wrong answers.
- The parts that fail are mostly calculations, drawings and parts with figures, which are concentrated in the structural and geotechnical exams. Explanations and parts without figures are almost always answered, and mostly correctly.
- Without the figures, the written answers score 15 to 20 points lower, so the models do read and use them.

## Data

We used both runs of v2. Eight models answered the 278 parts of eleven D-BAUG exams twice, except gpt-oss-120b, which reads no images and only answered the 108 parts without figures. DeepSeek V4.1 Flash, shown the figures, graded the answers (all but 3). We call a model strong when it scores at least 75% on the parts without figures, since these are the only parts every model was given. The strong models are DeepSeek V4.1 Flash, GLM-5.3 Flash, Qwen 3.6 35B, Kimi K2.7 and gpt-oss-120b, and the other three are Apertus v1.5 70B, Apertus v1.5 8B and Gemma 4 31B.

For each answer we look at what happened to the points of its part: they were either earned, or lost on a wrong or partial answer, on an empty answer, or on an answer that never came back or was not graded. This last case is rare (under 1% of the points). An empty answer is an answer without any text, and almost all of them come from the time limit: 336 of the 339 empty answers were cut off after 590 seconds, or earlier by the server, before the model had written anything, 2 were cut off at the token limit and 1 came back empty. Answers that were cut off while the model was already writing are rare (1% of the strong models' answers), and we count them with the wrong or partial answers.

## How each model fails

![Points earned and lost by each model](figures/baseline-v2/points.png)

The chart, taken from the [benchmark page](benchmark-v2.md#where-the-points-went), splits the points of each model into these parts. It shows two different ways of failing. Kimi and GLM rarely give a wrong answer, but they often run out of time: a third of Kimi's answers and a fifth of GLM's are empty, which costs them 54% and 40% of their points. Qwen, on the other hand, almost never runs out of time, but a quarter of its answers get less than half of the points, and DeepSeek lies in between. The three weaker models answer every part, and most of their answers are wrong.

Kimi and GLM's few wrong answers do not mean that they are more accurate than the others. They mostly finish the parts they can solve quickly, so their written answers are the easier parts. The number of empty answers also depends on the server: Kimi runs at CSCS, which ends every request after ten minutes, and DeepSeek's answers reached the time limit 31 times in the first run but only 9 times in the second, as the load on the server changed ([run to run](benchmark-v2.md#run-to-run)); 28 and 7 of these answers were left empty.

## Which questions fail

![How the answers earn and lose their points, by kind of part](figures/failure-modes/ways_types.png)

This chart splits the points in the same way, by the kind of answer a part asks for and by its figures, for the strong models on the left and the others on the right. The strong models earn most of the points of explanations and of parts without figures (86% and 88%), and they almost never leave these empty. On calculations, drawings and parts with figures, they lose more points to empty answers than to wrong ones, and the parts whose solution is a figure (mostly drawings) are the hardest, with only a third of their points earned. The other models answer everything, but they lose most of the points of calculations, drawings and parts with figures to wrong answers. Since gpt-oss-120b was only given the parts without figures, the strong models on the parts with figures are the other four.

![How the strong models earn and lose their points, by exam](figures/failure-modes/ways_exams.png)

The second chart shows the same split for the strong models, exam by exam. In Physics, Geologie and Hydrology they earn more than 90% of the points and leave almost nothing empty. In Stahlbeton, Baustatik I and II and Grundbau they earn only between 25% and 43% of the points, and empty answers account for most of what they lose. On 6 of the 11 exams, the strong models lose more points to empty answers than to wrong ones.

These two views overlap, since the calculations, drawings and figures are mostly in the structural and geotechnical exams. To separate the kind of part from the exam, we fitted a regression that compares parts within the same exam. Within an exam, figures in the question do not clearly make the strong models' written answers worse (−6 points, with a 95% interval from −13 to +1), but they make an empty answer more likely (+4 points, from +1 to +8). Later parts of a problem and parts with more points also run out of time more often. This is probably because long parts based on a figure take the reasoning models longer, so that they reach the time limit, which itself depends on the server ([benchmark page](benchmark-v2.md#the-time-limit-depends-on-the-server)).

Only three parts were failed by every strong model that wrote an answer: Stahlbeton Beispiel-Prüfung 5 3.b, Wasserbau HS 2024 1.2 and Verkehrsplanung FS 2020 5.d. Since the problems are still unreviewed drafts, these three parts should be checked in the database before they are counted as failures of the models.

## Do the models use the figures?

In v2, the models that read images were shown the figures, so the scores alone cannot tell whether they actually used them. We therefore had DeepSeek V4.1 Flash and Qwen 3.6 35B answer the 164 parts with figures in the question again, twice, without the figures and without anything in their place. Everything else stayed as in v2, including the grader, which was still shown the figures.

| Model | Run | Score with the figures | Without | Written answers with the figures | Without |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 1 | 54.1% | 41.7% | 71.1% | 53.4% |
| DeepSeek V4.1 Flash | 2 | 66.0% | 42.5% | 70.0% | 55.0% |
| Qwen 3.6 35B | 1 | 60.5% | 40.2% | 60.5% | 40.2% |
| Qwen 3.6 35B | 2 | 56.5% | 39.0% | 57.0% | 39.0% |

Without the figures, the written answers of both models score 15 to 20 points lower. Qwen almost never ran out of time, so its drop is the clearest measure, while DeepSeek's number of empty answers changed with the load on the server, which makes its written answers the better comparison. Part by part, 60 of the 164 parts lose 20 points or more without their figures, whereas the noise between the two runs of v2 would explain roughly 20 of them. Another 95 parts score about the same, either because their text already says enough or because the models fail them with and without the figures. Taking the noise into account, between a quarter and a third of the parts with figures need them.

## Limits and possible improvements

- **Run to run.** 72% of the strong models' failed answers are on parts they also failed in the other run. The failure rate of a single run is therefore reliable, but whether one particular part counts as failed can change from one run to the next.
- **The grader.** The [check of the graders](graders-v2.md#check-against-reference-grades) found that DeepSeek, shown the figures, gives about 3% of the part fewer points than the reference grades on answers drawn at random, and that on the answers the graders disagreed on most, it often did not credit a result carried forward or a correct method that differs from the official one. Some of the wrong answers above are therefore partly due to the grader.
- **The time limit.** The empty answers measure the models together with the time limit and the server. With a longer limit, Kimi and GLM would answer more parts, and some of their empty answers would become wrong ones. Running the empty parts again with a longer limit would show how much of this comes from the models' speed and how much from parts they cannot solve.
- **Two models in the experiment.** The figure experiment used two of the strong models, and the others may depend on the figures more or less.
- **Unreviewed drafts.** The problems of the database are not reviewed yet, and some parts need a value from an earlier part that their own text does not give ([graders-v2.md](graders-v2.md#limits-and-possible-improvements)).

## How to reproduce

`uv run python failures.py results/v2/_reports/11-exams --grader "DeepSeek V4.1 Flash with figures"` computes every table on this page from the saved grades and draws the two charts into the report, in `failures/<grader folder>/`. The figure experiment is [`runs/2026-11-05_ablation.sh`](../runs/2026-11-05_ablation.sh), with its results in `results/ablation/`, and [`runs/2026-11-06_ablation_parts.py`](../runs/2026-11-06_ablation_parts.py) compares it with v2 part by part. [`runs/rebuild_figures.sh`](../runs/rebuild_figures.sh) rebuilds the charts and copies them into `docs/figures/`.

## Appendix: other results of the grades

`failures.py` also writes a few tables that add detail to the results above:

- **Where on the rubric** (`rubric.csv`). When a strong model loses points on a written answer, it usually still gets part of it right: only 21% of these answers get nothing right, against 67% for the other models.
- **Within a problem** (`chain.csv`). After failing a part, a strong model fails the next part of the same problem 28% of the time, against 14% after a passed part. Since each part is sent on its own, this more likely shows that some problems are hard as a whole than a mistake carried from one answer into the next.
- **Features of a part** (`factors.csv`). The full regression behind the paragraph on overlapping views, across and within the exams, for the strong models and the others.
