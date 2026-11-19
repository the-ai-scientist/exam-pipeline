# Choosing the grader of baseline v2

In baseline v1 a single grader, Nemotron 3 Super, scored the parts whose solution has no figure and was never checked, although the project brief asks for grading that agrees with human grading. For v2 we therefore had six models grade the same answers, measured how much they agree, and checked them against reference grades on 75 answers. We chose DeepSeek V4.1 Flash shown the figures, which then graded run 2 as well.

## What was graded

We used the answers of run 1 of v2: seven models answered the 278 parts of eleven D-BAUG exams and gpt-oss-120b the 108 parts without figures, which gives 2,054 answers (dataset commit `f02fc50`, prompt version `2026-10-23.1`). The 175 empty answers get 0 without a request, which leaves 1,879 written answers.

Every grader gives a score per rubric criterion, chosen from the scores the criterion allows. Three graders run on EPFL's RCP (gpt-oss-120b, DeepSeek V4.1 Flash, Qwen 3.6 35B) and three on CSCS (Kimi K2.7, GLM-5.3, Nemotron 3 Super). A grader that is not shown the figures cannot grade the 43 parts whose solution is a figure, so the text passes graded 1,753 answers. DeepSeek, Qwen and Kimi read images, and graded all 2,054 answers a second time with the figures of the question and of the solution. A model shown the figures counts as a grader of its own, so the six models gave nine grading passes.

| Grader | Answers graded | Not graded | Median seconds per grade |
|---|---|---|---|
| gpt-oss-120b | 1,753 of 1,753 | 0 | 3 |
| DeepSeek V4.1 Flash | 1,753 of 1,753 | 0 | 11 |
| Qwen 3.6 35B | 1,753 of 1,753 | 0 | 29 |
| Kimi K2.7 | 1,752 of 1,753 | 1 | 32 |
| DeepSeek V4.1 Flash with figures | 2,053 of 2,054 | 1 | 14 |
| Qwen 3.6 35B with figures | 2,043 of 2,054 | 11 | 21 |
| Kimi K2.7 with figures | 2,047 of 2,054 | 7 | 36 |
| GLM-5.3 (sample of 55 parts) | 401 of 411 | 10 | 20 |
| Nemotron 3 Super | 1,346 of 1,753 | 407 | 4 |

An answer is not graded when every request for it failed, mostly because the grader ran into the server's time limit or its own token limit. GLM-5.3 is slow on long answers (a tenth of its grades took nearly three minutes), so it graded only a random sample of 55 parts, and Nemotron's requests failed with server errors on two days, so it did not finish. We call the other seven passes complete (at least 90% graded) and compare them on the written answers that every complete grader of the same kind graded, in % of the part, the share of the part's maximum points. The intervals come from the bootstrap over problems described in [pipeline.md](../system/pipeline.md#charts-of-the-models-analysispy).

## How much the graders agree

Krippendorff's α measures the agreement of several graders, from 0 for agreement by chance to 1 for identical grades. The four complete text graders reach α = 0.93 (0.90–0.95) and the three graders shown the figures 0.94 (0.92–0.96). On the answers that the graders did not all give 0 or all full marks, α drops to 0.52 and 0.61, so the high overall value comes mostly from answers that are clearly right or clearly wrong.

![How far each grader is from the median of the other graders](figures/graders-v2/consensus.png)

The chart shows each grader's mean distance from the median of the other complete graders, in % of the part. Kimi (4.3%) and DeepSeek (4.6%) are closest to the other text graders, followed by Qwen (5.3%) and gpt-oss (6.3%); with the figures, DeepSeek (4.5%) and Kimi (4.6%) are closer than Qwen (5.6%). Being close to the others does not mean being right, since graders can share a mistake.

![Each model's score under each complete grader](figures/graders-v2/ranking.png)

The chart shows each model's score under each complete grader, on the 108 parts without figures and on the 235 parts that every complete grader graded. On the parts without figures, six of the seven graders put the eight models in the same order. A model's score moves by up to 11 points from one grader to another, and the gap between two neighbouring models by up to 6 points, while the closest neighbours are only 1 point apart. Large differences between models hold under every grader but the order of close models depends on the grader.

![Points each grader gives each model, compared with the other graders](figures/graders-v2/family.png)

The chart shows, for each grader (rows) and each model (columns), how many more points the grader gives that model's answers than the other graders of the same kind, leaving out the graders from the grader's and the model's developers. The outlined cells are the model of each grader's own developer. gpt-oss is stricter than the others on almost every model and Qwen more lenient. Only Qwen shown the figures gives its own model clearly more than the other graders do (+4.8% of the part, against at most +1.9% on other models). DeepSeek's lean on DeepSeek V4.1 Flash (+2.6% as a text grader, −0.8% with the figures) is within what the other graders give that model.

![The same answers graded with and without the figures](figures/graders-v2/images.png)

The chart compares the same answers graded with and without the figures. On parts without any figure the two requests were identical, so the difference is the graders' own randomness: they give the same points to 93–94% of the answers both times. On parts with figures in the question it is 82–84%, so seeing the figures changes about one grade in ten beyond that randomness. DeepSeek becomes slightly stricter with the figures (−2.4% of the part), Qwen more lenient (+2.5%), and Kimi does not change (+0.2%).

## Check against reference grades

Agreement between graders does not show whether they grade correctly, so we built reference grades for 75 written answers of run 1:

- **50 answers drawn at random**, at most one per part, in six groups (no figures, figures in the question, figure as solution; graders agreed or not). The answers on which the graders disagreed were drawn more often, and each answer is weighted by its group's size over the number drawn, so the results describe the 1,872 written answers that every complete grader of their kind graded.
- **The 25 answers on which the complete graders disagreed most**, at most one per part and none of the 50. All 25 turned out to have figures. They are not a random sample and describe only themselves.

Each answer was graded per criterion from the same text and figures the graders were sent, before the graders' points were looked at. Every grade was then checked by hand against the official solution on a review sheet, and none had to be changed.

![Each grader's mean distance from the reference grades](figures/graders-v2/accuracy.png)

The chart shows each grader's mean absolute difference from the reference, on the 50 answers drawn at random (weighted) and on the 25 disputed ones. On answers drawn at random, DeepSeek with figures (3.1%), Kimi (3.2%) and DeepSeek (3.3%) are closest to the reference and give the same points to 85–87% of the answers. Their intervals overlap, so 50 answers cannot separate them, while gpt-oss (9.1%) is clearly further away. On the disputed answers every grader is much further from the reference, from 13.5% for the text passes of Kimi and DeepSeek to 40.5% for gpt-oss and 41.9% for Qwen with figures.

![Whether each grader gives more or fewer points than the reference grades](figures/graders-v2/bias.png)

The chart shows whether each grader gives more or fewer points than the reference. On the random sample, both DeepSeek passes give about 3% of the part fewer points (intervals −5.4 to −0.7 and −6.3 to −0.8) and Nemotron about 6%, while Kimi and Qwen cannot be told apart from the reference. On the disputed answers, gpt-oss gives 39% fewer points and DeepSeek with figures 18% fewer, while Qwen with figures gives 16% more. Reading these answers showed why: Qwen with figures gave full marks to answers that solved a different problem or copied a printed fallback value instead of computing it, gpt-oss gave almost no partial credit, and DeepSeek with figures rejected equivalent solutions that the exam's grading conventions explicitly accept. Our reference applies the conventions' carry-forward rule (a step that correctly uses a wrong earlier result still earns its points) generously, which explains part of the gap.

## Our choice

We chose DeepSeek V4.1 Flash shown the figures on 4 November, to grade run 2 and as the grader of the v2 charts, because:

- it grades all 278 parts, including the 43 whose solution is a figure, which only the graders shown the figures can do;
- among those three it is closest to the other graders (4.5% of the part) and to our reference on the random sample (3.1%);
- it failed on 1 of 2,054 answers, against 7 for Kimi and 11 for Qwen, and took a median of 14 seconds per grade, against 36 for Kimi;
- it runs on RCP, while the server errors hit the CSCS models;
- it shows no preference for its own model's answers.

Kimi with figures is as close to the other graders but slower, and failed on the longest answers, which the server ends after ten minutes. Qwen is ruled out by its leniency on difficult answers and its preference for its own model when shown the figures, gpt-oss by its distance from both the other graders and the reference, GLM-5.3 by its speed and Nemotron by the server errors.

On the disputed answers DeepSeek with figures is further from the reference than Kimi with figures (23.3% against 20.1%), but the intervals overlap widely, and the scores of v2 are made of answers like the random sample, not the disputed ones.

## Limits and possible improvements

- **One checker.** Every reference grade was checked by one person. A second checker would show how much two people agree, which is the best a grader can be expected to reach.
- **Small samples.** 50 answers separate the clearly worse graders from the better ones but not the best three from each other, and the 25 disputed answers describe only the hardest cases.
- **Parts that need an earlier part.** Each part is sent on its own, so a part that uses a value from an earlier part's text does not contain it. In Hydraulik FS 2022 4.b and Geodätische Messtechnik HS 2015 2.c the models invent the missing values, and the carry-forward rule becomes ambiguous. Adding the values to these parts' context in the database would fix this.
- **One run, one grading.** The comparison uses run 1, and each pass graded each answer once. Only DeepSeek, Kimi and Qwen graded the parts without figures twice, which measures their own randomness.
- **Possible changes to the grading.** The disputed answers show that graders ignore the exam's grading conventions although the prompt contains them, so the prompt could ask for them explicitly. Taking the median of several graders on the parts where they disagree would also reduce the effect of a single lenient or strict grader, at the cost of more requests.

## How to reproduce

The grading passes are in [`runs/2026-11-02_graders.sh`](../../runs/2026-11-02_graders.sh), the grading of run 2 in [`runs/2026-11-04_run2_grades.sh`](../../runs/2026-11-04_run2_grades.sh), and the check in [`runs/2026-11-04_check_sample.py`](../../runs/2026-11-04_check_sample.py). The reference grades stay in `results/v2/samples/`, with the other results. [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) recomputes every number and chart on this page from the saved grades.
