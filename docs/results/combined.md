# The corrector and the course excerpts together

The [corrector](corrector.md) and the [course excerpts](rag.md) each raised the scores by a few points when measured on their own. This page asks whether they add up. Each model answered the 241 parts in four ways that cross the two: with neither, with the excerpts only, with the corrector only, and with both, always with the continuation. The comparison ran on the answers of the full RAG run, so the corrector checks exactly the first answers that were graded without it.

**In short.** With both components, every model scores higher than with neither, by 3.3 to 5.1 points, and every one of these intervals excludes zero. The corrector raises every model's score without the excerpts, by 1.3 to 6.6 points, and with them by 2.3 to 2.7 points for three of the models, while Apertus's +0.5 could be chance. For three of the four models the corrector adds less on answers that already had the excerpts, though none of these differences can be told from chance. Gemma scores 2.8 points more with the corrector alone than with both, a difference whose interval includes zero.

## Setup

| Arm | First answer | Corrector |
|---|---|---|
| continue | the RAG run's answer without excerpts | none |
| + excerpts | the RAG run's answer with excerpts | none |
| + corrector | the RAG run's answer without excerpts, replayed | asked on 9 December |
| + excerpts + corrector | the RAG run's answer with excerpts, replayed | asked on 8 and 9 December |

<sub><i>Every arm uses the continuation (one more request for a request cut off at the time limit), 48,000 tokens and 590 seconds per request (290 for Gemma and Apertus). The first answers come from runs 1 to 3 of the RAG run, 27 and 28 November.</i></sub>

The two arms without a corrector are the full RAG run ([rag.md](rag.md)). For the two arms with a corrector, `solve --proposals` replayed each of those answers as the proposal and asked only the corrector ([harnesses.md](../harnesses.md#the-corrector)). Each corrected answer is therefore paired with the very answer it corrects, and the corrector's effect is measured without the noise of a second first answer. The effect of the excerpts, on the other hand, compares answers written separately, at the same time on the same servers.

**Missing answers.** When the corrector's answer was unusable, the proposal was handed in and keeps its grade, as the strategy prescribes (60 of Gemma's 723 answers without excerpts and 86 with them, 13 and 14 of Apertus's, at most one of DeepSeek's or Qwen's). Three proposals got no answer from the corrector at all and keep their grade too: two of DeepSeek's, whose corrector reasoned until the server ended the stream four times, and one of Apertus's, whose proposal contains a text that the server takes for an image tag and refuses. One answer of DeepSeek got no valid grade in one arm, even after a last grading pass with more attempts and tokens, and is left out of all four arms, and an answer missing from the RAG run counts 0 in its arms.

**Scores and intervals.** A score is the share of the maximum points over the 241 parts and the three runs. Each difference has a 95% interval from 2,000 bootstrap draws over the 86 problems, the same draws for every arm and effect.

## Scores

![The four arms' scores per model, with the change along each arrow](figures/2x2/2x2_scores.png)

<sub><i>Each square is one model. Left column without the corrector, right column with it; top row without the excerpts, bottom row with them. Along each arrow, the change in percentage points and its 95% interval. Blue arrows are changes whose interval excludes zero.</i></sub>

| Model | Continue | + excerpts | + corrector | + excerpts + corrector |
|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 83.6 | 86.0 | 86.8 | 88.3 |
| Qwen 3.6 35B | 66.3 | 69.1 | 67.7 | 71.4 |
| Gemma 4 31B | 27.9 | 29.1 | 34.5 | 31.8 |
| Apertus v1.5 70B | 18.1 | 20.9 | 19.4 | 21.4 |

<sub><i>Score in % of the maximum points, runs 1 to 3.</i></sub>

The horizontal arrows are the corrector, and all but one are blue: on the same first answers, the corrector raises every model's score without the excerpts, and with them for every model but Apertus, whose +0.5 could be chance. The vertical arrows are the excerpts, and most of them are grey, because answers written separately vary more and give wider intervals. The highest score of DeepSeek, Qwen and Apertus is in the bottom right corner, with both components. Gemma's is in the top right corner, with the corrector alone.

## How the two components combine

| Model | Corrector without excerpts | Corrector with excerpts | Excerpts without corrector | Excerpts with corrector | Both | Interaction |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | +3.2 (+1.6 to +5.0) | +2.3 (+0.6 to +4.1) | +2.4 (−1.0 to +5.8) | +1.5 (−0.4 to +3.6) | +4.7 (+2.3 to +7.3) | −0.9 (−3.2 to +1.4) |
| Qwen 3.6 35B | +1.4 (+0.3 to +2.5) | +2.3 (+0.2 to +4.5) | +2.7 (−0.3 to +5.9) | +3.7 (+1.5 to +6.1) | +5.1 (+2.5 to +7.8) | +0.9 (−1.3 to +3.3) |
| Gemma 4 31B | +6.6 (+3.4 to +10.2) | +2.7 (+0.7 to +4.8) | +1.1 (−2.6 to +5.7) | −2.8 (−5.7 to +0.6) | +3.8 (+0.3 to +8.5) | −3.9 (−8.1 to +0.1) |
| Apertus v1.5 70B | +1.3 (+0.6 to +2.1) | +0.5 (−0.7 to +1.5) | +2.8 (+0.3 to +5.8) | +2.0 (−0.6 to +4.9) | +3.3 (+0.7 to +6.3) | −0.9 (−2.3 to +0.4) |

<sub><i>Changes in percentage points with their 95% intervals. Both: the two components together against neither. Interaction: the corrector's change with the excerpts minus its change without them, which is zero when the two components add up exactly.</i></sub>

If the two components helped on different answers, their gains would add up and the interaction would be zero. For DeepSeek and Apertus the corrector gains about a point less with the excerpts, and for Qwen about a point more, all within what the choice of problems allows. For Gemma the corrector gains 6.6 points without the excerpts and only 2.7 with them, and once the corrector is there the excerpts' change turns negative (−2.8 points, with an interval that includes zero). Its interaction of −3.9 points has an interval (−8.1 to +0.1) that just includes zero, so the two components may help Gemma on the same answers: both raise its explanations, which the next section shows.

## What the corrector changes

| Model | Answers | Grade raised | Grade lowered | Same grade | Proposal handed in | Median seconds, first answer → corrector |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 723 | 96 | 54 | 573 | 0 | 110 → 120 |
| Qwen 3.6 35B | 723 | 105 | 86 | 532 | 0 | 85 → 59 |
| Gemma 4 31B | 723 | 185 | 78 | 400 | 60 | 20 → 30 |
| Apertus v1.5 70B | 723 | 97 | 71 | 542 | 13 | 18 → 15 |

<sub><i>Without the excerpts, runs 1 to 3. Raised, lowered or same: the corrected answer's grade against the grade of the answer it corrects. The answers where the proposal was handed in keep its grade and are counted apart.</i></sub>

The corrector changes the grade of a fifth to a quarter of the answers, and of 36% of Gemma's, and it raises more often than it lowers for every model: more than twice as often for Gemma and almost twice as often for DeepSeek. Qwen's corrector raises 105 grades but also lowers 86, which is why its net gain is small. The corrector takes about as long as the first answer, so an answer with it costs about twice the time.

![The corrector's change by kind of part and by figure, without and with the excerpts](figures/2x2/2x2_corrector_by_group.png)

<sub><i>The corrector's change on the same first answers, per model, without (left) and with (right) the excerpts, over all parts, per kind of part and by whether the question shows a figure. Framed and bold: the interval excludes zero. The choices are only 22 parts in 8 problems, so their intervals are wide.</i></sub>

For DeepSeek and Qwen, the corrector's gain comes mostly from the calculations and the parts with a figure, where it recomputes the key results. For Gemma it comes from the explanations, +21.9 points without the excerpts, and from the parts without a figure, +23.1. These are also the parts where the excerpts help Gemma most ([rag.md](rag.md)), which explains the overlap above: with the excerpts, Gemma's corrector still gains 8.7 points on the explanations, but from a higher start.

## Run by run

| Model | Corrector without excerpts, runs 1 / 2 / 3 | Corrector with excerpts, runs 1 / 2 / 3 |
|---|---|---|
| DeepSeek V4.1 Flash 1017 | +1.6 / +3.1 / +4.8 | +3.0 / +1.7 / +2.2 |
| Qwen 3.6 35B | +1.4 / +1.0 / +1.8 | +3.5 / +0.9 / +2.6 |
| Gemma 4 31B | +5.1 / +7.2 / +7.5 | −0.5 / +2.0 / +6.5 |
| Apertus v1.5 70B | +2.3 / +0.4 / +1.3 | +1.4 / +0.2 / −0.2 |

The corrector raises the score in every run without the excerpts, for every model. With the excerpts it does so in every run for DeepSeek and Qwen, while Gemma's and Apertus's runs scatter around a small gain.

## Against the earlier comparison of the corrector

Théo's comparison of the corrector ([corrector.md](corrector.md)) asked the models for new first answers in both arms, in the same nights. It found +3.0 points for DeepSeek, +1.5 for Qwen and +1.2 for Apertus, against +3.2, +1.4 and +1.3 here without the excerpts, so two different designs give the same result for these three models. For Gemma it found −3.0 points against +6.6 here. Gemma's server garbles whole exams at a time, so with new first answers in each arm the garbling falls on different parts in the two arms, while here both arms share the same first answers.

## Limits

- **Paired and unpaired arrows.** The corrector's changes compare the same first answers and the excerpts' changes compare separate answers, so the corrector's intervals are narrower by design. A grey vertical arrow does not mean that the excerpts help less than the corrector.
- **Runs 1 to 3.** The corrector without excerpts ran on three runs, so the whole comparison uses runs 1 to 3 of the RAG run, which ran five. Over all five runs the excerpts' changes without the corrector are slightly different ([rag.md](rag.md)).
- **Groupings after the fact.** The kinds of part and the split by figure were chosen after the RAG run's results.
- **Different days.** The first answers were written in November and the corrections in December. The corrector has its own full budget, but the servers' speed was not the same.
- **The grader** is DeepSeek, which also grades its own answers, and the problems are unreviewed drafts.

## How to reproduce

The corrections come from [`runs/2026-12-08_correct_continue_replayed.sh`](../../runs/2026-12-08_correct_continue_replayed.sh) (without excerpts) and [`runs/2026-12-08_rag_correct_continue.sh`](../../runs/2026-12-08_rag_correct_continue.sh) (with them), which replay the answers of [`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh). [`runs/2026-12-09_correct_compare.py`](../../runs/2026-12-09_correct_compare.py) compares each corrected arm with the answers it corrects, and [`runs/2026-12-10_2x2.py`](../../runs/2026-12-10_2x2.py) computes the four arms, the effects and the interaction, and draws the two charts.
