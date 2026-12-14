# The combined harness: corrector and RAG

This page measures the [corrector](corrector.md) and [RAG](rag.md) together. Each model answered the 241 questions in four configurations, all with the timeout continuation: the continuation alone, with RAG, with the corrector, and with both.

**In short.** With both components, every model scores 3.3 to 5.1 pp higher than with the continuation alone, and all four differences are statistically significant. Gemma's highest observed score, however, is with the corrector alone, 2.8 pp above its score with both, a difference whose interval includes zero. Over all questions, every model's interaction interval includes zero, so the data cannot tell whether the effects of the two components add up.

## Setup

The two configurations without a corrector are runs 1 to 3 of the [RAG experiment](rag.md), from 27 and 28 November. For the two with a corrector, `solve --proposals` reused each of those responses as the proposal and sent only the corrector's request, on 8 and 9 December ([harnesses.md](../harnesses.md#the-corrector)). The corrector's effect therefore compares each corrected answer with the very response it corrects, within each RAG condition, while RAG's effect compares responses generated separately, although at the same time on the same servers. The proposer and the corrector each have the budget of one request ([inference constraints](../benchmark.md#inference-constraints)).

**When the proposal's grade is used.** So that the grader's noise on an unchanged answer does not count as an effect of the corrector, a corrected answer keeps the grade of its proposal when its final text is the proposal's, or when no corrected answer was saved. One answer of DeepSeek got no valid grade in one configuration and is left out of all four.

<details>
<summary>How often the proposal's grade was used</summary>

The first case is mostly answers whose corrector output was unusable, so the strategy handed in the proposal: 60 of Gemma's 723 answers without RAG and 86 with it, 13 and 14 of Apertus's, and one answer each of DeepSeek and Qwen with RAG. In nine more, the corrector wrote out the proposal unchanged. The second case, a corrector request cut off or refused by the server, happened for two answers of DeepSeek and one of Apertus, all with RAG.

</details>

**Scores and statistics.** Each difference, in percentage points (pp), has a 95% confidence interval from a bootstrap over the 86 problems, with the same draws for every configuration. We call a difference statistically significant when its interval excludes zero, without correcting for the number of comparisons ([details](../benchmark.md#scores-and-statistics)).

## Scores

![Scores with RAG, a corrector, or both](figures/2x2/2x2_scores.png)

<sub><i>Every configuration includes the continuation. The boxes show each model's score in % of the maximum points over runs 1 to 3; horizontal arrows add the corrector and vertical arrows add RAG, each with the change in pp and its 95% confidence interval. Grey arrows have intervals that include zero. The corrector's intervals hold the initial responses fixed, while RAG's compare responses generated separately; over all five runs of the RAG experiment, RAG's change without the corrector differs slightly.</i></sub>

Without RAG, all four corrector gains had 95% confidence intervals that excluded zero. With RAG, the estimated gains were positive for all four models. For Apertus, the estimate was +0.5 pp, with a 95% confidence interval from −0.7 to +1.5 pp. Most of RAG's arrows are grey: in this experiment their intervals are wider than the corrector's ([Limits](#limits)). The highest score of DeepSeek, Qwen and Apertus is with both components, and Gemma's with the corrector alone.

## How the two components combine

The interaction is the corrector's gain with RAG minus its gain without RAG; it is zero when the two effects add up exactly. Over all questions it lies between −3.9 pp (Gemma) and +0.9 pp (Qwen), and every interval includes zero.

| Model | Corrector without RAG | Corrector with RAG | RAG without corrector | RAG with corrector | Both | Interaction |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | +3.2 (+1.6 to +5.0) | +2.3 (+0.6 to +4.1) | +2.4 (−1.0 to +5.8) | +1.5 (−0.4 to +3.6) | +4.7 (+2.3 to +7.3) | −0.9 (−3.2 to +1.4) |
| Qwen 3.6 35B | +1.4 (+0.3 to +2.5) | +2.3 (+0.2 to +4.5) | +2.7 (−0.3 to +5.9) | +3.7 (+1.5 to +6.1) | +5.1 (+2.5 to +7.8) | +0.9 (−1.3 to +3.3) |
| Gemma 4 31B | +6.6 (+3.4 to +10.2) | +2.7 (+0.7 to +4.8) | +1.1 (−2.6 to +5.7) | −2.8 (−5.7 to +0.6) | +3.8 (+0.3 to +8.5) | −3.9 (−8.1 to +0.1) |
| Apertus v1.5 70B | +1.3 (+0.6 to +2.1) | +0.5 (−0.7 to +1.5) | +2.8 (+0.3 to +5.8) | +2.0 (−0.6 to +4.9) | +3.3 (+0.7 to +6.3) | −0.9 (−2.3 to +0.4) |

<sub><i>Changes in percentage points with their 95% confidence intervals. Both: the two components together against neither. The interaction is computed from the scores. Differences are computed before rounding.</i></sub>

For Gemma the corrector gains 6.6 pp without RAG and only 2.7 pp with it, so its interaction of −3.9 pp (−8.1 to +0.1) only just includes zero. By question type, Gemma's interaction is statistically significant on the explanations (−13.2 pp, 95% CI −24.0 to −3.2), the multiple-choice questions (−8.9 pp, −23.2 to −2.4) and the questions without figures (−16.8 pp, −28.6 to −6.1), but these subgroup results are exploratory ([Limits](#limits)). A possible explanation, not tested answer by answer, is that both components improve the same answers of Gemma, mostly its explanations.

## What the corrector changes

| Model | Answers | Grade raised | Grade lowered | Same grade | Proposal handed in | Median seconds, initial response → corrector |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 722 | 96 | 53 | 573 | 0 | 110 → 120 |
| Qwen 3.6 35B | 723 | 105 | 86 | 532 | 0 | 85 → 59 |
| Gemma 4 31B | 723 | 185 | 78 | 400 | 60 | 20 → 30 |
| Apertus v1.5 70B | 723 | 97 | 71 | 542 | 13 | 18 → 15 |

<sub><i>Without RAG, runs 1 to 3, on the answers of the comparison (one answer of DeepSeek without a valid grade is left out). Raised, lowered or same: the corrected answer's grade against the grade of the response it corrects. Proposal handed in: the answers for which the strategy handed in the proposal because the corrector's output was unusable; they keep its grade and are not counted in the other columns. The few answers in which the corrector wrote out the proposal unchanged also keep its grade and count as the same grade.</i></sub>

The corrector changes the grade of about a fifth to a quarter of the answers, and of 36% of Gemma's, and it raises more grades than it lowers for every model: more than twice as many for Gemma and almost twice as many for DeepSeek. Qwen's corrector raises 105 grades but also lowers 86, which is why its net gain is small. The corrector's request takes about as long as the initial response or less (last column); [corrector.md](corrector.md#cost) compares the total time per answer.

By question type, the corrector's gain for DeepSeek and Qwen comes mostly from the calculations and the questions with a figure, whose key results its instruction asks it to recompute. For Gemma it comes from the explanations (+21.9 pp without RAG) and the questions without a figure (+23.1 pp), the same questions on which RAG helps Gemma most.

<details>
<summary>The corrector's change by question type</summary>

![Corrector gains by question type, without and with RAG](figures/2x2/2x2_corrector_by_group.png)

<sub><i>The corrector's change on the same initial responses, in pp with its 95% confidence interval below, per model without and with RAG; each row's intervals resample only the problems with questions in that row. These comparisons are exploratory: the groups were chosen after seeing the RAG results, and the intervals are not adjusted for the number of cells. The 22 multiple-choice questions come from only 8 problems, so their intervals are wide.</i></sub>

With RAG, Gemma's corrector still gains 8.7 pp on the explanations, but from a higher starting score, which may explain the interaction above.

</details>

## Run by run

Without RAG, the corrector raises the score in every run for every model. With RAG it does so in every run for DeepSeek and Qwen, while Gemma's and Apertus's runs scatter around a small gain.

<details>
<summary>The corrector's change in each run</summary>

| Model | Corrector without RAG, runs 1 / 2 / 3 | Corrector with RAG, runs 1 / 2 / 3 |
|---|---|---|
| DeepSeek V4.1 Flash | +1.6 / +3.1 / +4.8 | +3.0 / +1.7 / +2.2 |
| Qwen 3.6 35B | +1.4 / +1.0 / +1.8 | +3.5 / +0.9 / +2.6 |
| Gemma 4 31B | +5.1 / +7.2 / +7.5 | −0.5 / +2.0 / +6.5 |
| Apertus v1.5 70B | +2.3 / +0.4 / +1.3 | +1.4 / +0.2 / −0.2 |

</details>

## Against the earlier comparison of the corrector

Our separate comparison of the corrector ([corrector.md](corrector.md)) generated new initial responses in both configurations, in the same nights. It found +3.0 pp for DeepSeek, +1.5 for Qwen and +1.2 for Apertus, against +3.2, +1.4 and +1.3 here without RAG, so the two designs give similar results for these three models. For Gemma it found −3.0 pp against +6.6 here. Gemma's server garbles whole exams at a time, so with new initial responses in each configuration the garbling falls on different questions in the two configurations, while here both configurations share the same initial responses. Many of these shared responses are garbled ([rag.md](rag.md#gemmas-garbled-answers)). The corrector rewrites them, so part of Gemma's gain here may just be repaired garbling.

## Every configuration on the 241 questions

![Each model's score with one request, with the timeout continuation and with its best harness](figures/2x2/ladder.png)

<sub><i>The single-request score is the continuation score of this page minus the continuation's gain measured on 14 November.</i></sub>

| Configuration | Experiment | Dates | Runs | DeepSeek | Qwen | Gemma | Apertus |
|---|---|---|---|---|---|---|---|
| single request | [continuation](continuation.md#without-the-physics-exam) | 14 Nov | 1–2 | 69.1 | 61.8 | 30.5 | 17.5 |
| continuation | [continuation](continuation.md#without-the-physics-exam) | 14 Nov | 1–2 | 84.1 | 66.4 | 30.6 | 17.6 |
| single request + concise note | [v3](baseline.md#the-concise-prompt-experiment-v3) | 23 Nov | 2 | 64.3 | 66.7 | 19.8 | 18.5 |
| corrector + concise note | [corrector, first run](corrector.md#the-first-run-in-november) | 24 Nov | 2 | 74.6 | 67.7 | 24.1 | 19.0 |
| continuation | [RAG](rag.md) | 27–29 Nov | 5 | 83.7 | 66.3 | 27.5 | 17.7 |
| continuation + RAG | [RAG](rag.md) | 27–29 Nov | 5 | 86.4 | 69.0 | 28.9 | 21.0 |
| continuation | this page | 27–28 Nov | 3 | 83.6 | 66.3 | 27.9 | 18.1 |
| continuation + RAG | this page | 27–28 Nov | 3 | 86.0 | 69.1 | 29.1 | 20.9 |
| continuation + corrector | this page | 27–28 Nov, corrected 8–9 Dec | 3 | 86.8 | 67.7 | **34.5** | 19.4 |
| continuation + RAG + corrector | this page | 27–28 Nov, corrected 8–9 Dec | 3 | **88.3** | **71.4** | 31.8 | **21.4** |
| continuation | [corrector](corrector.md) | 8–9 Dec | 3 | 82.9 | 66.4 | 31.1 | 18.4 |
| continuation + corrector | [corrector](corrector.md) | 8–9 Dec | 3 | 85.9 | 67.9 | 28.1 | 19.5 |

<sub><i>Score in % of the points of the 241 questions, mean over the runs. Bold: each model's highest score. Compare only rows of the same experiment, since experiments differ in night, prompt and server load. The 14 November experiment used v2's prompt.</i></sub>

## Limits

- **Paired and independent comparisons.** The corrector's changes compare the same initial responses, while RAG's compare responses generated separately, which may make RAG's intervals wider. A grey vertical arrow therefore does not mean that RAG helps less than the corrector.
- **Runs 1 to 3.** The corrector without RAG was run on three runs, so the whole comparison uses runs 1 to 3 of the RAG run, which had five. Over all five runs the changes from RAG without the corrector are slightly different ([rag.md](rag.md)).
- **Post-hoc groupings.** The question types and the split by figure were chosen after seeing the RAG run's results, and their intervals are not adjusted for multiple comparisons, so the results by group are exploratory.
- **Different days.** The initial responses were generated in November and the corrections in December. The corrector has its own full budget, but the server's throughput was not the same. The corrections ran at the same time as the runs of [corrector.md](corrector.md), on the same servers.
- **The grader** is DeepSeek, which also grades its own answers ([benchmark.md](../benchmark.md#limits)).

## How to reproduce

The corrections come from [`runs/2026-12-08_correct_continue_replayed.sh`](../../runs/2026-12-08_correct_continue_replayed.sh) (without RAG) and [`runs/2026-12-08_rag_correct_continue.sh`](../../runs/2026-12-08_rag_correct_continue.sh) (with RAG), which reuse the responses of [`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh). [`runs/2026-12-09_correct_compare.py`](../../runs/2026-12-09_correct_compare.py) compares each corrected configuration with the responses it corrects, and [`runs/2026-12-10_2x2.py`](../../runs/2026-12-10_2x2.py) computes the four configurations, the effects and the interaction, and draws the two charts.
