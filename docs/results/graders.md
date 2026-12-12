# The grader

Every answer is graded by a model, which awards points for each criterion of the question's rubric after comparing the answer with the official solution ([how-it-works.md](../how-it-works.md#5-grade-the-grader-scores-each-criterion) shows one grade). In baseline v1, Nemotron 3 Super graded alone and its grades were never checked, although the project brief asks for grading that agrees with human grading. For v2, six models graded the same answers, and we compared them with each other and with reference grades on 75 answers. We chose DeepSeek V4.1 Flash given the figures, which has graded every experiment since.

**In short.** Of the three graders closest to the reference grades, DeepSeek V4.1 Flash given the figures is the only one that can grade every question, including those whose solution is a figure, and it almost never failed. On 50 answers sampled at random, its points differ from the reference by 3.1% of a question's points on average, and it is slightly strict: it awards about 3% fewer points than the reference (95% CI −5.4 to −0.7). On the 25 answers on which the graders disagreed most, every grader is much further from the reference, DeepSeek with figures by 23.3%. Large differences between models hold under every grader, but models a few pp apart can swap places: Qwen's score moves by 11 pp from one grader to another.

## What was graded

The graders graded the answers of run 1 of v2: seven models answered the 278 questions of eleven exams and gpt-oss-120b the 108 questions without figures, which gives 2,054 answers. The 175 empty answers get 0 without a grading request, which leaves 1,879 written answers.

Three candidate graders run on RCP (gpt-oss-120b, DeepSeek V4.1 Flash, Qwen 3.6 35B) and three on CSCS (Kimi K2.7, GLM-5.3, Nemotron 3 Super). A grader that is not given the figures cannot grade the 43 questions whose solution is a figure, so the text-only passes graded 1,753 answers. DeepSeek, Qwen and Kimi accept images, and graded all 2,054 answers a second time with the figures of the question and of the solution. A model given the figures counts as a separate grader, so the six models gave nine grading passes.

| Grader | Answers graded | Not graded | Median seconds per grade |
|---|---|---|---|
| gpt-oss-120b | 1,753 of 1,753 | 0 | 3 |
| DeepSeek V4.1 Flash | 1,753 of 1,753 | 0 | 11 |
| Qwen 3.6 35B | 1,753 of 1,753 | 0 | 29 |
| Kimi K2.7 | 1,752 of 1,753 | 1 | 32 |
| DeepSeek V4.1 Flash with figures | 2,053 of 2,054 | 1 | 14 |
| Qwen 3.6 35B with figures | 2,043 of 2,054 | 11 | 21 |
| Kimi K2.7 with figures | 2,047 of 2,054 | 7 | 36 |
| GLM-5.3 (sample of 55 questions) | 401 of 411 | 10 | 20 |
| Nemotron 3 Super | 1,346 of 1,753 | 407 | 4 |

<sub><i>An answer is not graded when every request for it failed, mostly because the grader reached the server's time limit or its own token limit.</i></sub>

GLM-5.3 is slow on long answers, so it graded only a random sample of 55 questions, and Nemotron did not finish because of server errors. The other seven passes are complete: each graded at least 90% as many different questions as the pass of its kind that graded the most ([definition](../reference/commands.md#comparing-graders-graderspy)). The comparisons below use the written answers that every complete grader of the same kind (text-only or with figures) graded, and give differences between grades in % of a question's points.

## How much the graders agree

Krippendorff's α measures the agreement of several graders, from 0 for agreement no better than chance to 1 for identical grades. The four complete text-only graders reach α = 0.93 (95% CI 0.90 to 0.95) and the three graders given the figures 0.94 (0.92 to 0.96). This comes mostly from answers that the panel grades 0 or full marks: on the 390 and 394 answers whose median grade is partial credit, α drops to 0.52 (0.42 to 0.60) and 0.61 (0.53 to 0.69). Each grader's mean distance from the median of the others is between 4.3% and 6.3% of a question's points (first chart in *Additional grader checks* below), but graders can agree and share a mistake.

![A model's score under each of the seven grading passes](figures/graders-v2/ranking.png)

<sub><i>Each dot is a model's score under one of the seven grading passes, and dots with nearly equal scores overlap. The spread is the model's highest score minus its lowest. The dash marks gpt-oss-120b, which answered only the questions without figures.</i></sub>

Six of the seven passes put the models in the same order on the questions without figures, and five on the 235 questions that all seven graded. There, Qwen's score varies by 11 pp from one pass to another, but the gap between two neighbouring models changes by up to 6 pp. The choice of grader can therefore change the order only of models that score close together.

DeepSeek's grades for its own model were within the range of the other graders. Giving graders the figures changed about one grade in ten, more often than grading the same answers twice did.

<details>
<summary>Additional grader checks</summary>

![How far each grader is from the median of the other graders](figures/graders-v2/consensus.png)

<sub><i>Each grader's mean distance from the median of the other complete graders, in % of a question's points, with its 95% confidence interval. Rings mark GLM-5.3 and Nemotron, which graded only some of the answers.</i></sub>

![Points each grader gives each model, compared with the other graders](figures/graders-v2/family.png)

<sub><i>Each cell is how many more or fewer points a grader awards a model's answers than the other graders do, in % of a question's points. An outlined cell pairs a grader with the model of its own developer. Only Qwen given the figures awards its own model more than the other graders do (+4.8%).</i></sub>

![The same answers graded with and without the figures](figures/graders-v2/images.png)

<sub><i>Each grader graded the same answers twice, once with the figures and once without. On questions without figures (grey) the difference is the grader's own variation. On questions with figures (blue), DeepSeek becomes slightly stricter with them (−2.4% of a question's points), Qwen more lenient (+2.5%), and Kimi does not change.</i></sub>

</details>

## Check against reference grades

Agreement between graders does not show whether they grade correctly, so we made reference grades for 75 written answers of run 1:

- **50 randomly sampled answers**, at most one per question, in six strata (no figures, figures in the question, figure as the solution; graders agreeing or not). The answers on which the graders disagreed were sampled more often, and each answer is weighted by its stratum's size over the number drawn from it, so the results describe the 1,872 written answers that every complete grader of their kind graded. Since at most one answer was drawn per question, the weights are approximate.
- **The 25 answers on which the complete graders disagreed most**, at most one per question and none of the 50. All 25 have figures. They are not a random sample and describe only themselves.

Each answer was graded per criterion from the same text and figures the graders were sent, before the graders' points were looked at. Every grade was then checked by hand against the official solution on a review sheet, and none had to be changed. The 95% confidence intervals below resample the answers 2,000 times with their weights, unlike the other intervals of the project, which resample problems.

Two measures compare a grader with the reference. The mean absolute difference shows how far a grader's points are from the reference in either direction, so it measures accuracy. The mean signed difference, the grader's points minus the reference, shows whether the grader gives more or fewer points on average, its bias. Errors in opposite directions cancel in the signed difference, so a grader can be unbiased and still inaccurate.

![Each grader's mean distance from the reference grades](figures/graders-v2/accuracy.png)

<sub><i>The mean absolute difference between a grader's points and the reference grade, in % of a question's points, with its 95% confidence interval. Left the 50 randomly sampled answers, right the 25 disputed ones. A count after an interval is how many of the 50 or 25 answers that grader graded: the text-only passes skip the questions whose solution is a figure, Kimi with figures graded 23 of the disputed answers, and GLM-5.3 (a sample) and Nemotron (unfinished), drawn as rings, are not complete graders. Grey is the median of the graders taken as one grader.</i></sub>

On the random sample, DeepSeek with figures, Kimi and DeepSeek are closest to the reference (3.1% to 3.3%) and award the same points to 85% to 87% of the answers, but each has a wide interval, from about 1% to 6%, so the sample does not rank them. gpt-oss is further away (9.1%). On the disputed answers every grader is much further from the reference, from 13.5% to 41.9%, though the passes did not all grade the same answers: the text-only passes graded only the 20 whose solution has no figure.

![Whether each grader awards more or fewer points than the reference grades](figures/graders-v2/bias.png)

<sub><i>The grader's points minus the reference, in % of a question's points: left of 0 the grader is stricter, right of 0 more lenient. The counts on the right are as in the previous chart.</i></sub>

On the random sample, both DeepSeek passes award about 3% fewer points than the reference (95% CI −5.4 to −0.7 and −6.3 to −0.8) and Nemotron, on the 26 answers it graded, about 6% fewer, while Kimi and Qwen are not distinguishable from the reference. On the disputed answers gpt-oss awards 39% fewer points on the 20 it graded and DeepSeek with figures 18% fewer on all 25, while Qwen with figures awards 16% more, with an interval (−2.5 to +34.4) that includes zero. Reading these answers showed why. Qwen with figures gave full marks to answers that solved a different problem or copied a printed fallback value instead of computing it, gpt-oss gave almost no partial credit, and DeepSeek with figures rejected equivalent solutions that the exam's grading conventions explicitly accept. The reference applies the conventions' carry-forward rule (a step that correctly uses a wrong earlier result still earns its points) generously, which explains part of the gap.

## Our choice

We chose DeepSeek V4.1 Flash given the figures on 4 November. It grades all 278 questions, including the 43 whose solution is a figure, which only the graders given the figures can do. Among those three it is the closest to the other graders (4.5% of a question's points) and has the lowest point estimate against the reference on the random sample (3.1%). It failed on 1 of 2,054 answers, against 7 for Kimi and 11 for Qwen, took a median of 14 seconds per grade against 36 for Kimi, and runs on RCP, while the server errors affected the CSCS models. It did not favour its own model's answers beyond the range of the other graders (−0.8% of a question's points).

Kimi with figures is as close to the other graders but slower, and it failed on the longest answers. On the disputed answers it is slightly closer to the reference (20.1% against 23.3%), but on 23 answers rather than 25, and the benchmark's answers resemble the random sample rather than the disputed ones. We ruled out Qwen because of its leniency on difficult answers and its preference for its own model when given the figures, gpt-oss because of its distance from both the other graders and the reference, GLM-5.3 because of its speed and Nemotron because of the server errors.

## The grader's new name

On 11 November the server stopped listing DeepSeek V4.1 Flash and began listing DeepSeek-V4.1-Flash-1017, which may be a newer version of the same model. It graded 60 answers of v2 again. On the questions without figures it awarded the same points to 29 of 30 answers, about as often as the old name agreed with itself (93% to 94%), and on the questions with figures to 24 of 30, with differences in both directions. With 60 answers, this check can reveal a large change in the grader but not a small one. Every later experiment uses the new name for all the configurations it compares.

## Limits

- **One checker.** Every reference grade was checked by one person. A second checker would show how much two people agree on the same answers.
- **Small samples.** 50 answers point to the worse graders but cannot rank the best three, and the 25 disputed answers describe only the hardest cases. The new name was checked on 60 answers only.
- **Questions that need an earlier result.** Each question is sent on its own, so a question that uses a value computed in an earlier question does not contain it. In question 4.b of Hydraulics I (spring 2022) and 2.c of Geodetic Metrology (autumn 2015) the models invent the missing values, and the carry-forward rule becomes ambiguous. Adding the values to these questions' context in the database would fix this.
- **One run, one grading.** The comparison uses run 1, and each pass graded each answer once.
- **Possible improvements.** The disputed answers show that graders ignore the exam's grading conventions although the prompt contains them, so the prompt could ask for them explicitly. Taking the median of several graders on the questions where they disagree would also reduce the effect of a single lenient or strict grader, at the cost of more requests.

## How to reproduce

The grading passes are in [`runs/2026-11-02_graders.sh`](../../runs/2026-11-02_graders.sh), the grading of run 2 in [`runs/2026-11-04_run2_grades.sh`](../../runs/2026-11-04_run2_grades.sh), the check against the reference in [`runs/2026-11-04_check_sample.py`](../../runs/2026-11-04_check_sample.py) and the check of the new name in [`runs/2026-11-12_grader_1017_check.py`](../../runs/2026-11-12_grader_1017_check.py). `graders.py` computes the agreement, ranking, own-model and figure comparisons. [`runs/rebuild_figures.sh`](../../runs/rebuild_figures.sh) rebuilds this page's tables and charts from the saved grades and reference grades, without any request to a model. The reference grades are in `results/v2/samples/` with the other results, which are not in the repository.
