# The grader

Every answer is graded by a model, which gives points per criterion of the part's rubric after comparing the answer with the official solution ([how-it-works.md](../how-it-works.md#5-grade-the-grader-scores-each-criterion) shows one grade). In baseline v1 a single grader, Nemotron 3 Super, graded the parts whose solution has no figure and was never checked, although the project brief asks for grading that agrees with human grading. For v2 we therefore had six models grade the same answers, measured how much they agree, and checked them against reference grades on 75 answers. We chose DeepSeek V4.1 Flash shown the figures, which has graded every experiment since, from 11 November under its new name DeepSeek V4.1 Flash 1017.

**In short.** The graders agree closely on answers that are clearly right or clearly wrong, and much less on the others. On 50 answers drawn at random, the best three graders are within about 3% of a part's points of the reference grades, and DeepSeek with figures gives about 3% fewer points than the reference, so the scores are slightly conservative. On the 25 answers on which the graders disagreed most, every grader is far from the reference. A model's score moves by up to 11 points from one grader to another, so large differences between models hold under every grader, while the order of two close models can depend on it.

## What was graded

The graders graded the answers of run 1 of v2: seven models answered the 278 parts of eleven exams and gpt-oss-120b the 108 parts without figures, which gives 2,054 answers. The 175 empty answers get 0 without a request, which leaves 1,879 written answers.

Three graders run on RCP (gpt-oss-120b, DeepSeek V4.1 Flash, Qwen 3.6 35B) and three on CSCS (Kimi K2.7, GLM-5.3, Nemotron 3 Super). A grader that is not shown the figures cannot grade the 43 parts whose solution is a figure, so the text passes graded 1,753 answers. DeepSeek, Qwen and Kimi read images, and graded all 2,054 answers a second time with the figures of the question and of the solution. A model shown the figures counts as a grader of its own, so the six models gave nine grading passes.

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

<sub><i>An answer is not graded when every request for it failed, mostly because the grader ran into the server's time limit or its own token limit.</i></sub>

GLM-5.3 is slow on long answers, so it graded only a random sample of 55 parts, and Nemotron's requests failed with server errors on two days, so it did not finish. The other seven passes, which graded at least 90% of their answers, are called complete, and the comparisons below use the written answers that every complete grader of the same kind graded. Differences are given in % of the part, the share of the part's maximum points.

## How much the graders agree

Krippendorff's α measures the agreement of several graders, from 0 for agreement by chance to 1 for identical grades. The four complete text graders reach α = 0.93 (0.90 to 0.95) and the three graders shown the figures 0.94 (0.92 to 0.96). On the answers that the graders did not all give 0 or all full marks, α drops to 0.52 and 0.61, so the high overall value comes mostly from answers that are clearly right or clearly wrong. Each grader's mean distance from the median of the others is between 4.3% and 6.3% of the part ([chart](figures/graders-v2/consensus.png)), but being close to the others does not mean being right, since graders can share a mistake.

![Each model's score under each complete grader](figures/graders-v2/ranking.png)

<sub><i>Each dot is a model's score under one complete grader, on the parts without figures (left) and on the 235 parts that every complete grader graded (right). The spread is the distance between a model's highest and lowest score.</i></sub>

On the parts without figures, six of the seven graders put the eight models in the same order. A model's score moves by up to 11 points from one grader to another, and the gap between two neighbouring models by up to 6 points, while the closest neighbours are only 1 point apart.

Two more charts look at particular effects. A grader could favour the model of its own developer ([chart](figures/graders-v2/family.png)): only Qwen shown the figures gives its own model clearly more than the other graders do (+4.8% of the part), and DeepSeek's lean on its own model (+2.6% as a text grader, −0.8% with the figures) is within what the other graders give that model. Showing the figures changes about one grade in ten beyond the graders' own randomness ([chart](figures/graders-v2/images.png)): DeepSeek becomes slightly stricter with them (−2.4% of the part), Qwen more lenient (+2.5%), and Kimi does not change.

## Check against reference grades

Agreement between graders does not show whether they grade correctly, so we made reference grades for 75 written answers of run 1:

- **50 answers drawn at random**, at most one per part, in six groups (no figures, figures in the question, figure as the solution; graders agreeing or not). The answers on which the graders disagreed were drawn more often, and each answer is weighted by its group's size, so the results describe the 1,872 written answers that every complete grader of their kind graded.
- **The 25 answers on which the complete graders disagreed most**, at most one per part and none of the 50. All 25 have figures. They are not a random sample and describe only themselves.

Each answer was graded per criterion from the same text and figures the graders were sent, before the graders' points were looked at. Every grade was then checked by hand against the official solution on a review sheet, and none had to be changed.

![Each grader's mean distance from the reference grades](figures/graders-v2/accuracy.png)

<sub><i>The mean absolute difference between a grader's points and the reference grade, in % of the part, with its 95% interval. Left the 50 answers drawn at random, right the 25 disputed ones. Rings are the graders that graded only some of the answers, grey the median of the graders taken as one grader.</i></sub>

On the answers drawn at random, DeepSeek with figures (3.1%), Kimi (3.2%) and DeepSeek (3.3%) are closest to the reference and give the same points to 85% to 87% of the answers. Their intervals overlap, so 50 answers cannot separate them, while gpt-oss (9.1%) is further away, though its interval (4.6 to 15.4) overlaps theirs. On the disputed answers every grader is much further from the reference, from 13.5% for the text passes of Kimi and DeepSeek, which graded only the 20 of the 25 answers whose solution has no figure, to 40.5% for gpt-oss and 41.9% for Qwen with figures.

![Whether each grader gives more or fewer points than the reference grades](figures/graders-v2/bias.png)

<sub><i>The grader's points minus the reference, in % of the part: left of 0 the grader is stricter, right of 0 more lenient.</i></sub>

On the random sample both DeepSeek passes give about 3% of the part fewer points than the reference (intervals −5.4 to −0.7 and −6.3 to −0.8) and Nemotron about 6% fewer, while Kimi and Qwen cannot be told apart from the reference. On the disputed answers gpt-oss gives 39% fewer points and DeepSeek with figures 18% fewer, while Qwen with figures gives 16% more, with an interval (−2.5 to +34.4) that includes zero. Reading these answers showed why. Qwen with figures gave full marks to answers that solved a different problem or copied a printed fallback value instead of computing it, gpt-oss gave almost no partial credit, and DeepSeek with figures rejected equivalent solutions that the exam's grading conventions explicitly accept. The reference applies the conventions' carry-forward rule (a step that correctly uses a wrong earlier result still earns its points) generously, which explains part of the gap.

## Our choice

We chose DeepSeek V4.1 Flash shown the figures on 4 November. It grades all 278 parts, including the 43 whose solution is a figure, which only the graders shown the figures can do. Among those three it is the closest to the other graders (4.5% of the part) and to the reference on the random sample (3.1%). It failed on 1 of 2,054 answers, against 7 for Kimi and 11 for Qwen, took a median of 14 seconds per grade against 36 for Kimi, and runs on RCP, while the server errors hit the CSCS models. It also shows no preference for its own model's answers.

Kimi with figures is as close to the other graders but slower, and it failed on the longest answers. Qwen is ruled out by its leniency on difficult answers and its preference for its own model when shown the figures, gpt-oss by its distance from both the other graders and the reference, GLM-5.3 by its speed and Nemotron by the server errors. On the disputed answers DeepSeek with figures is further from the reference than Kimi with figures (23.3% against 20.1%), but the intervals overlap widely, and the scores are made of answers like the random sample rather than the disputed ones.

## The grader's new name

On 11 November the server stopped listing DeepSeek V4.1 Flash and began listing DeepSeek-V4.1-Flash-1017, which may be a newer version of the same model. To check whether it grades like the grader of v2, it graded 60 answers of v2 again ([script](../../runs/2026-11-12_grader_1017_check.py)). On the parts without figures it gave the same points to 29 of 30 answers, about as often as the old name agreed with itself (93% to 94%). On the parts with figures it gave the same points to 24 of 30, with differences in both directions. Every later experiment uses the new name, and the comparisons of a harness with its baseline always use the same grader on both sides.

## Limits

- **One checker.** Every reference grade was checked by one person. A second checker would show how much two people agree, which is the best a grader can be expected to reach.
- **Small samples.** 50 answers point to the worse graders but cannot separate the best three from each other, and the 25 disputed answers describe only the hardest cases. The new name was checked on 60 answers only.
- **Parts that need an earlier part.** Each part is sent on its own, so a part that uses a value from an earlier part's text does not contain it. In Hydraulik FS 2022 4.b and Geodätische Messtechnik HS 2015 2.c the models invent the missing values, and the carry-forward rule becomes ambiguous. Adding the values to these parts' context in the database would fix this.
- **One run, one grading.** The comparison uses run 1, and each pass graded each answer once.
- **Possible changes.** The disputed answers show that graders ignore the exam's grading conventions although the prompt contains them, so the prompt could ask for them explicitly. Taking the median of several graders on the parts where they disagree would also reduce the effect of a single lenient or strict grader, at the cost of more requests.

## How to reproduce

The grading passes are in [`runs/2026-11-02_graders.sh`](../../runs/2026-11-02_graders.sh), the grading of run 2 in [`runs/2026-11-04_run2_grades.sh`](../../runs/2026-11-04_run2_grades.sh), and the check against the reference in [`runs/2026-11-04_check_sample.py`](../../runs/2026-11-04_check_sample.py). The reference grades stay in `results/v2/samples/` with the other results, which are not in the repository. [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) recomputes every number and chart on this page from the saved grades.
