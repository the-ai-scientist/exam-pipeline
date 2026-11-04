# Comparing graders on the answers of baseline v2

This page describes how six grader models were compared on the first run of baseline v2, which grader was chosen for the second run and for the charts of v2, and why. In baseline v1 a single grader, Nemotron 3 Super, scored every answer and was never checked, although the project brief asks for grading that agrees with human grading. Before grading v2, several graders were therefore run on the same answers, so that their agreement could be measured and the dependence of the results on the grader made visible, and a sample of answers was graded again by hand as a reference.

Status on 4 November 2026: the reference grades of the check in the last section are Claude's grades, which I am checking answer by answer. Until that check is finished, every number measured against the reference is preliminary; the charts and tables are regenerated from the checked grades with one command (see the end of the page).

## Setup

The answers are those of run 1 of baseline v2: eight models answered the 278 parts of eleven D-BAUG exams, with a limit of 48,000 tokens or 590 seconds per answer (290 seconds for Gemma and Apertus), which gives 2,054 answers (dataset commit `f02fc50`, prompt version `2026-10-23.1`). An empty answer gets 0 on every criterion without a request to the grader, which concerns 175 answers.

Six models graded these answers, one score per rubric criterion from the scores the criterion allows. Three of them run on EPFL's RCP (gpt-oss-120b, DeepSeek V4.1 Flash, Qwen 3.6 35B) and three on CSCS (Kimi K2.7, GLM-5.3, Nemotron 3 Super), all through the Swiss AI server. A grader that is not shown the figures cannot grade the 43 parts whose official solution is a figure, so the text passes graded 1,753 answers. DeepSeek, Qwen and Kimi read images and graded all 2,054 answers a second time with the figures of the question and of the solution. GLM-5.3 takes about three minutes per grade under load and graded a sample of 55 parts drawn with equal probability. Nemotron's requests failed with server errors on two days, so it graded only 1,346 of its answers, and its planned second grading of the same answers was not run.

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
| Nemotron 3 Super | 1,346 of 1,753 | – | 4 |

An answer is "not graded" when every request for it failed, mostly because the grader did not finish within the server's time limit or its token limit; such answers are left out of the comparisons below. A grader is called complete when it graded at least 90% of its answers: all passes except GLM-5.3 and Nemotron. The comparisons between graders use the written answers that every complete grader of the same kind graded, and every interval comes from drawing the problems (or, in the check, the answers) again with replacement 2,000 times.

## How much the graders agree

Krippendorff's α measures the agreement of several graders on the same answers, from 0 for agreement by chance to 1 for identical grades. On the points as a share of the part, the four complete text graders reach α = 0.93 (0.90–0.95) and the three graders shown the figures 0.94 (0.92–0.96). Multiple-choice parts are graded identically by all of them, and written explanations least alike among the text graders (0.88). On the answers that the graders did not all give 0 or all full marks, α drops to 0.52 for the text graders and 0.61 for the graders shown the figures, so the high overall value comes largely from answers that are clearly right or clearly wrong.

![How close each grader is to the others](figures/graders-v2/consensus.png)

<sub><i>Each grader's mean distance from the median of the other complete graders, in % of the part.</i></sub>

Kimi (4.3% of the part) and DeepSeek (4.6%) are closest to the other text graders, followed by Qwen (5.3%) and gpt-oss (6.3%); among the graders shown the figures, DeepSeek (4.5%) and Kimi (4.6%) are closer than Qwen (5.6%). The intervals of the first three overlap. Being close to the others is not the same as being right, since graders can share a mistake.

![The models' scores under each grader](figures/graders-v2/ranking.png)

<sub><i>Each model's score under each of the seven complete graders, on the 108 parts without figures and on the 235 parts every complete grader graded.</i></sub>

On the parts without figures, six of the seven complete graders put the eight models in the same order (DeepSeek, GLM Flash, Qwen, Kimi, gpt-oss, Apertus 70B, Gemma, Apertus 8B); on all 235 parts, five of seven. A model's score moves by up to 11 points from one grader to another, and the gap between two neighbouring models by up to 6 points, while the closest neighbours are 1 point apart. Large differences between models therefore hold under every grader, but the order of models a few points apart depends on the grader.

![Each grader's lean on each model's answers](figures/graders-v2/family.png)

<sub><i>Each grader's points on each model's answers minus those of the graders of other families, in % of the part; the grader's own family is outlined.</i></sub>

Comparing graders on the same model's answers separates a preference for the own family from a grader's general strictness: gpt-oss is stricter than the others on almost every model, and Qwen more lenient. Only Qwen shown the figures gives its own model clearly more than the other graders do (+4.8% of the part, against at most +1.9% on the other models). DeepSeek gives DeepSeek V4.1 Flash +2.6% as a text grader and −0.8% with the figures, which is within what the other graders give that model.

![What showing the figures changes](figures/graders-v2/images.png)

<sub><i>The same answers graded with and without the figures: on parts without figures the two requests were identical.</i></sub>

On parts without any figure the requests with and without figures were identical, so the difference measures the graders' own randomness: they give the same points to 93–94% of the answers both times. On parts with figures in the question they give the same points to 82–84%, so seeing the figures changes about one grade in ten beyond that randomness. On average DeepSeek becomes stricter (−2.4% of the part), Qwen more lenient (+2.5%) and Kimi does not change (+0.2%).

## Check against reference grades

Agreement between graders does not show whether they grade correctly, so 75 written answers of run 1 were graded again as a reference:

- **50 answers drawn at random** in six groups (no figures, figures in the question, figures in the solution; graders agreed or not), at most one per part, with the answers on which the graders disagreed drawn more often than their share. Each answer is weighted by its group's size over the number drawn, so the results describe all 1,872 written answers.
- **The 25 answers on which the complete graders disagreed most**, measured by the standard deviation of their points, at most one per part and none of the 50. The ranking in points rather than in % of the part favours large parts, where the grader moves a score most; all 25 turned out to have figures. These answers are not a random sample and describe only themselves.

Claude graded each answer from the same text and figures the graders were sent, recorded its points per criterion with a reason before looking at the graders' points, and did not change them afterwards. I then check each grade on a review sheet. Claude counts as a closed-model API in this project, so reading the solutions and rubrics of these 75 parts is an exception to the rule that solutions and rubrics are not sent to closed models; I allowed it for this check only, and no other part was read.

![How far each grader is from the reference grades](figures/graders-v2/accuracy.png)

<sub><i>Each grader's mean absolute difference from the reference grade, in % of the part (preliminary: reference not yet checked).</i></sub>

| Grader | Random sample (weighted) | Same points | Disputed answers | Same points |
|---|---|---|---|---|
| DeepSeek V4.1 Flash with figures | 3.1 (1.2–5.9) | 85% | 23.3 (14.0–34.3) | 20% |
| Kimi K2.7 | 3.2 | 87% | 13.5 (7.2–22.4) | 30% |
| DeepSeek V4.1 Flash | 3.3 | 86% | 13.5 (8.2–19.3) | 20% |
| Median of the graders | 3.9 | 81% | 20.7 | 16% |
| Kimi K2.7 with figures | 4.5 | 79% | 20.1 | 17% |
| Qwen 3.6 35B with figures | 6.1 | 77% | 41.9 | 4% |
| Qwen 3.6 35B | 6.3 | 77% | 26.8 | 15% |
| gpt-oss-120b | 9.1 (4.6–15.4) | 73% | 40.5 | 10% |

On answers drawn at random, the best graders differ from the reference by about 3% of the part on average and give the same points to 85–87% of the answers; their intervals overlap, so the 50 answers cannot separate DeepSeek with figures, Kimi and DeepSeek. gpt-oss is furthest away. On the disputed answers every grader is much further from the reference, and the text passes of Kimi and DeepSeek are closest.

![Harsher or more lenient than the reference](figures/graders-v2/bias.png)

<sub><i>Each grader's mean signed difference from the reference, in % of the part (preliminary).</i></sub>

On answers drawn at random the graders stay within a few percent of the reference: both passes of DeepSeek give about 3% of the part fewer points (intervals −5.4 to −0.7 and −6.3 to −0.8) and Nemotron about 6%, while Kimi and Qwen cannot be told apart from it. On the disputed answers most graders give fewer points than the reference, gpt-oss by 39% of the part and DeepSeek with figures by 18%, while Qwen with figures gives more (+16%). Reading those answers shows where this comes from: Qwen with figures gave full marks to answers that solved a different problem or copied the printed fallback value instead of computing it, gpt-oss gave almost no partial credit, and DeepSeek with figures did not accept equivalent solutions that the exam's grading conventions explicitly accept (stiffness matrices that keep the rotations at hinged ends as unknowns, any consistent strut angle). The reference, in turn, applies the conventions' carry-forward rule generously, which explains part of the difference.

## Choice of grader

DeepSeek V4.1 Flash shown the figures was chosen on 4 November to grade run 2 of v2 and as the grader of the v2 charts, so that both runs are graded by the same model. The reasons were:

- it grades all 278 parts, including the 43 whose solution is a figure, which only the three graders shown the figures can do;
- among those three it is closest to the other graders (4.5% of the part) and on the random sample closest to the reference (3.1%, preliminary);
- it failed on 1 of 2,054 answers, against 7 for Kimi and 11 for Qwen, and needed a median of 14 seconds per grade, against 36 for Kimi;
- it runs on RCP, while the CSCS models were the ones affected by the server errors;
- it shows no preference for its own model's answers.

Kimi K2.7 with figures, the earlier choice, is as close to the other graders but slower and failed on the longest answers, which the server ends after about ten minutes. Qwen is ruled out by its leniency on difficult answers and by the preference for its own model when shown the figures, gpt-oss by its distance from both the other graders and the reference, GLM-5.3 by its speed and Nemotron by the server errors.

Two points are open until my check of the reference is finished. DeepSeek with figures is stricter than the reference on the disputed answers, so the choice depends on whether the checked reference confirms the generous reading of the carry-forward rule and the conventions. If the check reverses the result, run 2 can be graded again with another grader, which takes a few hours (a night for Kimi). The answers DeepSeek failed to grade will be left out of the v2 scores rather than counted as 0 (decided on 4 November, not yet implemented).

## Limits

- **Reference grades.** The reference is Claude's grading, checked by me, not independent grading by people. A second checker (my teammate) would measure how much two people agree, which is the best a grader can be expected to reach.
- **Small samples.** 50 answers separate the clearly worse graders from the better ones but not the best three from each other; the 25 disputed answers describe only the hardest cases.
- **Parts that depend on earlier parts.** Each part is sent on its own, so a part that uses the result of an earlier part does not contain it. In Hydraulik 2022 4.b the depth needed for the flow is only in the text of 4.a, and in Geodätische Messtechnik 2015 2.c the values from 2.a are missing; the models invent them, and the rule that results carried forward from the answer's own earlier result earn the points becomes ambiguous.
- **One run, one grading.** The comparison uses run 1 only, and each pass graded each answer once. Only DeepSeek, Kimi and Qwen graded the parts without figures twice, with identical requests, which shows their own randomness; for the other graders it is not measured.
- **Incomplete graders.** GLM-5.3 graded a sample and Nemotron did not finish, so both are reported but not compared with the others on the same answers.

## Possible improvements

- Finish the check and let my teammate check a part of it, so that the agreement between two people is known.
- Make the parts that depend on earlier parts self-contained in the question database, by adding the needed values to their context.
- Ask the grader explicitly to apply the exam's grading conventions, which the prompt already contains, since the disputed answers show that graders ignore them.
- Use the median of several graders on the parts where they disagree, which would need more requests but would reduce the effect of a single lenient or strict grader.

## How to run

```bash
uv run python pipeline.py --results results/v2 report problemdb/data --allow-draft
uv run python graders.py results/v2/_reports/11-exams        # tables and charts in graders/
uv run python runs/2026-11-04_check_sample.py compare        # each grader against the reference, 50 answers
uv run python runs/2026-11-04_check_sample.py --sample check-disputed compare
uv run python runs/2026-11-04_check_sample.py charts         # accuracy and bias charts
```

The grading passes are in `runs/2026-11-02_graders.sh` and the grading of run 2 in `runs/2026-11-04_run2_grades.sh`. After my check, the review sheets export `leo.json` into `results/v2/samples/check-50/` and `check-disputed/`; running `compare` and `charts` with `--reference leo.json` replaces the preliminary numbers.
