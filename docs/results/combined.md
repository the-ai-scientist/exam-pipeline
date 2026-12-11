# The combined harness: corrector and RAG

The [corrector](corrector.md) and [RAG](rag.md) each raised the scores by a few pp when measured on their own. This page asks whether their effects add up when both are used. Each model answered the 241 questions in four configurations, all with the timeout continuation: the continuation alone, with RAG, with the corrector, and with both. The comparison reuses the model responses of the full RAG run, so the corrector checks exactly the initial responses that were graded without it.

**In short.** With both components, every model scores 3.3 to 5.1 pp higher than with the continuation alone, and all four differences are statistically significant. Gemma's highest observed score, however, is with the corrector alone, 2.8 pp above its score with both, a difference whose interval includes zero. Whether the effects of the two components add up remains uncertain: over all questions, no model's interaction is statistically significant, and the intervals range from −8.1 to +3.3 pp.

## Setup

| Configuration | Initial response | Corrector |
|---|---|---|
| continue | the RAG run's response without RAG | none |
| + RAG | the RAG run's response with RAG | none |
| + corrector | the RAG run's response without RAG, reused | run on 9 December |
| + RAG + corrector | the RAG run's response with RAG, reused | run on 8 and 9 December |

<sub><i>Every configuration uses the continuation. Each agent of an answer, the proposer and the corrector alike, may use 48,000 tokens and 590 seconds across its requests (290 for Gemma and Apertus), and a continuation has a budget of the same size on top of the agent's ([benchmark.md](../benchmark.md#inference-constraints)). The initial responses come from runs 1 to 3 of the RAG run, 27 and 28 November.</i></sub>

The two configurations without a corrector are the full RAG run ([rag.md](rag.md)). For the two configurations with a corrector, `solve --proposals` reused each of those responses as the proposal and sent only the corrector's request ([harnesses.md](../harnesses.md#the-corrector)). Each corrected answer is therefore paired with the very response it corrects, which controls for the variability of the first inference request. The effect of RAG, on the other hand, compares responses generated separately, although at the same time on the same servers.

**When the proposal's grade is used.** A corrected answer keeps the grade of the proposal it corrects in two cases, so that the grader's noise on an unchanged answer does not count as an effect of the corrector. The first is when the saved final answer has exactly the proposal's text. Mostly, the corrector's output was unusable and the strategy handed in the proposal as the final answer: in 60 of Gemma's 723 answers without RAG and 86 with it, in 13 and 14 of Apertus's, and in one answer each of DeepSeek and Qwen with RAG. In nine more answers, six without RAG and three with it, mostly DeepSeek's, the corrector wrote out the proposal's text unchanged. The second case is when no corrected answer was saved, because the server cut off or refused the corrector's request. This happened for two answers of DeepSeek and one of Apertus, all with RAG, which count as if the corrector changed nothing. One question of Apertus has no answer in either configuration with RAG in one run and scores 0 in both. One answer of DeepSeek got no valid grade in one configuration and is left out of all four.

**Scores and statistics.** A score is the share of the maximum points over the 241 questions and the three runs. Each difference, in percentage points (pp), has a 95% confidence interval from 2,000 bootstrap draws over the 86 problems, with the same draws for every configuration and effect. We call a difference statistically significant when its interval excludes zero, without correcting for the number of comparisons on this page ([details](../benchmark.md#scores-and-statistics)).

## Scores

![The four configurations' scores per model, with the change along each arrow](figures/2x2/2x2_scores.png)

<sub><i>Each square is one model. Left column without the corrector, right column with it; top row without RAG, bottom row with it. Along each arrow, the change in percentage points and its 95% confidence interval. Blue arrows are changes whose interval excludes zero.</i></sub>

| Model | Continue | + RAG | + corrector | + RAG + corrector |
|---|---|---|---|---|
| DeepSeek V4.1 Flash | 83.6 | 86.0 | 86.8 | 88.3 |
| Qwen 3.6 35B | 66.3 | 69.1 | 67.7 | 71.4 |
| Gemma 4 31B | 27.9 | 29.1 | 34.5 | 31.8 |
| Apertus v1.5 70B | 18.1 | 20.9 | 19.4 | 21.4 |

<sub><i>Score in % of the maximum points, runs 1 to 3.</i></sub>

The horizontal arrows are the corrector, and all but one are blue: on the same initial responses, the corrector raises every model's score without RAG, and with RAG for every model but Apertus, whose +0.5 pp is not statistically significant. The vertical arrows are RAG, and most of them are grey: in this experiment their intervals are wider than the corrector's. RAG's changes compare responses generated separately, which may contribute to the wider intervals, but the bootstrap over problems does not isolate that contribution. The highest score of DeepSeek, Qwen and Apertus is in the bottom right corner, with both components. Gemma's is in the top right corner, with the corrector alone.

## How the two components combine

| Model | Corrector without RAG | Corrector with RAG | RAG without corrector | RAG with corrector | Both | Interaction |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | +3.2 (+1.6 to +5.0) | +2.3 (+0.6 to +4.1) | +2.4 (−1.0 to +5.8) | +1.5 (−0.4 to +3.6) | +4.7 (+2.3 to +7.3) | −0.9 (−3.2 to +1.4) |
| Qwen 3.6 35B | +1.4 (+0.3 to +2.5) | +2.3 (+0.2 to +4.5) | +2.7 (−0.3 to +5.9) | +3.7 (+1.5 to +6.1) | +5.1 (+2.5 to +7.8) | +0.9 (−1.3 to +3.3) |
| Gemma 4 31B | +6.6 (+3.4 to +10.2) | +2.7 (+0.7 to +4.8) | +1.1 (−2.6 to +5.7) | −2.8 (−5.7 to +0.6) | +3.8 (+0.3 to +8.5) | −3.9 (−8.1 to +0.1) |
| Apertus v1.5 70B | +1.3 (+0.6 to +2.1) | +0.5 (−0.7 to +1.5) | +2.8 (+0.3 to +5.8) | +2.0 (−0.6 to +4.9) | +3.3 (+0.7 to +6.3) | −0.9 (−2.3 to +0.4) |

<sub><i>Changes in percentage points with their 95% confidence intervals. Both: the two components together against neither. Interaction: the corrector's gain in score with RAG minus its gain without RAG, computed from the scores; it is zero when the two effects add up exactly.</i></sub>

The interaction is computed from the scores: it is the corrector's gain in score with RAG minus its gain without RAG, and it is zero when the two effects add up exactly. For DeepSeek and Apertus the corrector gains about 1 pp less with RAG, and for Qwen about 1 pp more, all well within the intervals. For Gemma the corrector gains 6.6 pp without RAG and only 2.7 pp with it, and once the corrector is used, the change from RAG turns negative (−2.8 pp, with an interval that includes zero). Its interaction of −3.9 pp has an interval (−8.1 to +0.1) that just includes zero, so over all questions the data cannot tell whether the two effects add up for Gemma. By question type, Gemma's interaction is statistically significant on the explanations (−13.2 pp, 95% CI −24.0 to −3.2), the multiple-choice questions (−8.9 pp, −23.2 to −2.4) and the questions without figures (−16.8 pp, −28.6 to −6.1). These subgroup results are exploratory: the groups were chosen after the RAG run's results were seen, and the intervals are not adjusted for the number of groups and models compared. One possible explanation is that both components improve the same answers of Gemma, since both mostly raise its explanations, as the next section shows; the analysis does not compare the two components answer by answer.

## What the corrector changes

| Model | Answers | Grade raised | Grade lowered | Same grade | Proposal handed in | Median seconds, initial response → corrector |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 722 | 96 | 53 | 573 | 0 | 110 → 120 |
| Qwen 3.6 35B | 723 | 105 | 86 | 532 | 0 | 85 → 59 |
| Gemma 4 31B | 723 | 185 | 78 | 400 | 60 | 20 → 30 |
| Apertus v1.5 70B | 723 | 97 | 71 | 542 | 13 | 18 → 15 |

<sub><i>Without RAG, runs 1 to 3, on the answers of the comparison (one answer of DeepSeek without a valid grade is left out). Raised, lowered or same: the corrected answer's grade against the grade of the response it corrects. Proposal handed in: the answers for which the strategy handed in the proposal because the corrector's output was unusable; they keep its grade and are not counted in the other columns. The few answers in which the corrector wrote out the proposal unchanged also keep its grade and count as the same grade.</i></sub>

The corrector changes the grade of a fifth to a quarter of the answers, and of 36% of Gemma's, and it raises more grades than it lowers for every model: more than twice as many for Gemma and almost twice as many for DeepSeek. Qwen's corrector raises 105 grades but also lowers 86, which is why its net gain is small. The corrector takes about as long as the initial response, so an answer with it takes about twice the time.

![The corrector's change by question type and by figure, without and with RAG](figures/2x2/2x2_corrector_by_group.png)

<sub><i>The corrector's change on the same initial responses, per model, without (left) and with (right) RAG, over all questions, per question type and by whether the question includes a figure. Each row's intervals come from resampling the problems with questions in that row, with the observed responses held fixed. Framed and bold: the interval excludes zero, each cell on its own, without adjustment for the number of cells. There are only 22 multiple-choice questions in 8 problems, so their intervals are wide.</i></sub>

For DeepSeek and Qwen, the corrector's gain comes mostly from the calculations and the questions with a figure, whose key results its instruction asks it to recompute. For Gemma it comes from the explanations, +21.9 pp without RAG, and from the questions without a figure, +23.1 pp. These are also the questions on which RAG helps Gemma most ([rag.md](rag.md)), which may explain the interaction above: with RAG, Gemma's corrector still gains 8.7 pp on the explanations, but from a higher starting score.

## Run by run

| Model | Corrector without RAG, runs 1 / 2 / 3 | Corrector with RAG, runs 1 / 2 / 3 |
|---|---|---|
| DeepSeek V4.1 Flash | +1.6 / +3.1 / +4.8 | +3.0 / +1.7 / +2.2 |
| Qwen 3.6 35B | +1.4 / +1.0 / +1.8 | +3.5 / +0.9 / +2.6 |
| Gemma 4 31B | +5.1 / +7.2 / +7.5 | −0.5 / +2.0 / +6.5 |
| Apertus v1.5 70B | +2.3 / +0.4 / +1.3 | +1.4 / +0.2 / −0.2 |

Without RAG, the corrector raises the score in every run for every model. With RAG it does so in every run for DeepSeek and Qwen, while Gemma's and Apertus's runs scatter around a small gain.

## Against the earlier comparison of the corrector

Théo's comparison of the corrector ([corrector.md](corrector.md)) generated new initial responses in both configurations, in the same nights. It found +3.0 pp for DeepSeek, +1.5 for Qwen and +1.2 for Apertus, against +3.2, +1.4 and +1.3 here without RAG, so the two designs give similar results for these three models. For Gemma it found −3.0 pp against +6.6 here. Gemma's server garbles whole exams at a time, so with new initial responses in each configuration the garbling falls on different questions in the two configurations, while here both configurations share the same initial responses.

## Limits

- **Paired and independent comparisons.** The corrector's changes compare the same initial responses, which controls for the variability of the first inference request, while RAG's changes compare responses generated separately. In this experiment RAG's intervals are wider; the separately generated responses may contribute to this, but the bootstrap over problems does not isolate their contribution. A grey vertical arrow therefore does not mean that RAG helps less than the corrector.
- **Runs 1 to 3.** The corrector without RAG was run on three runs, so the whole comparison uses runs 1 to 3 of the RAG run, which had five. Over all five runs the changes from RAG without the corrector are slightly different ([rag.md](rag.md)).
- **Post-hoc groupings.** The question types and the split by figure were chosen after seeing the RAG run's results, and their intervals are not adjusted for multiple comparisons, so the results by group are exploratory.
- **Different days.** The initial responses were generated in November and the corrections in December. The corrector has its own full budget, but the server's throughput was not the same.
- **The grader** is DeepSeek, which also grades its own answers, and the converted problems have not yet been reviewed against the original exams ([benchmark.md](../benchmark.md#limits)).

## How to reproduce

The corrections come from [`runs/2026-12-08_correct_continue_replayed.sh`](../../runs/2026-12-08_correct_continue_replayed.sh) (without RAG) and [`runs/2026-12-08_rag_correct_continue.sh`](../../runs/2026-12-08_rag_correct_continue.sh) (with RAG), which reuse the responses of [`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh). [`runs/2026-12-09_correct_compare.py`](../../runs/2026-12-09_correct_compare.py) compares each corrected configuration with the responses it corrects, and [`runs/2026-12-10_2x2.py`](../../runs/2026-12-10_2x2.py) computes the four configurations, the effects and the interaction, and draws the two charts.
