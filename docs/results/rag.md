# Retrieval-augmented generation (RAG)

This page asks whether passages from a course's study material raise the models' scores, and on which questions. Each model answered every question of the ten exams in two configurations that differ in one thing only: in one, the question comes alone, and in the other, five short passages of the course's material come with it, retrieved by searching that material with the question. [harnesses.md](../harnesses.md#retrieval-augmented-generation-rag) describes the corpus and the retrieval. Students prepare for these exams with the same kind of material, so the passages give the models part of what a student would have studied.

**In short.** Over all ten exams, every model scores a little higher with RAG, by 1.4 to 3.2 pp, but the difference is statistically significant only for Qwen and Apertus: DeepSeek's interval only just includes zero, and Gemma's is wide. In an exploratory split, on the questions without a figure in the prompt the gain is statistically significant for every model, from 4.5 pp (DeepSeek) to 21.7 pp (Gemma), while on the questions with a figure, which include almost all calculations, no model gains measurably and Gemma loses. In an exploratory review of 30 selected answer pairs, the answer with RAG was better in substance in 13 of the 24 pairs the grader scored higher and gave the course's own list or definition in 6, while in 5 the grader may have rewarded wording; every draft verdict was then checked by hand and confirmed. With the passages, the median prompt per answer was 1,600 to 2,100 tokens longer, Apertus timed out more often, and Gemma's answers were garbled more often.

## Setup

The four models answered the 241 questions of the ten exams in five runs of each configuration, all with the timeout continuation: without RAG (`bare+continue`) and with it (`bare+continue+rag-courses`). Both configurations ran at the same time on the same servers, from 27 to 29 November. The passages come from 230 documents of the ten courses and were retrieved once before the run, so in every run a question got the same five passages. A score is the share of the maximum points over all questions and runs. Each change is in percentage points (pp), with a 95% confidence interval from a paired bootstrap over the 86 problems ([benchmark.md](../benchmark.md#scores-and-statistics)). The pairing is by question: the two configurations generate their responses separately, so each change also contains the variability between responses. We call a change statistically significant when its interval excludes zero.

## Over all exams

| Model | Without RAG | With RAG | Change (pp) | 95% CI | Change in each run |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash | 83.7 | 86.4 | +2.6 | −0.1 to +5.5 | +3.6, +2.0, +1.7, +2.5, +3.5 |
| Qwen 3.6 35B | 66.3 | 69.0 | +2.7 | +0.2 to +5.3 | +0.1, +5.2, +2.9, +2.2, +3.0 |
| Gemma 4 31B | 27.5 | 28.9 | +1.4 | −1.5 to +5.2 | −0.4, −0.4, +4.2, −2.6, +6.4 |
| Apertus v1.5 70B | 17.7 | 21.0 | +3.2 | +1.0 to +6.0 | +3.0, +1.4, +4.1, +2.1, +5.7 |

<sub><i>Score in % of the maximum points of the 241 questions, five runs. The change is computed before rounding.</i></sub>

This page uses all five runs. The [combined experiment](combined.md) uses runs 1 to 3 of the same run, with the same continuation-only answers as its reference, so its estimates of RAG alone differ slightly: Qwen's change rounds to +2.7 pp in both, with an interval of +0.2 to +5.3 over five runs and −0.3 to +5.9 over three.

DeepSeek, Qwen and Apertus score higher with RAG in all five runs, and Gemma in two. The totals hide changes in both directions: for each model, RAG raises the score of 52 to 83 questions by more than 5% of their points and lowers that of 29 to 59.

## By question type

![Change in score with RAG per question type and model, with its 95% confidence interval](figures/rag-full/rag_by_group.png)

<sub><i>The change with RAG per question type and model, with its 95% confidence interval. Each row's interval resamples only the problems that have questions in that row. The last two blocks split the explanations and the calculations by whether the question shows a figure.</i></sub>

Every model gains on the 95 questions without a figure in the prompt, by 4.5 to 21.7 pp, and none gains measurably on the 146 with one, where Gemma loses 3.2 pp. The calculations carry 624 of the 832.5 points and show no significant change except Gemma's loss of 3.7 pp. The 22 multiple-choice questions gain as well, significantly for Qwen and Gemma, and since a ticked option cannot earn points for its wording, wording alone cannot explain that gain. Why the questions with a figure do not gain is not established. The retrieval uses only the question's text, so a question whose content lies mostly in its figure may retrieve less relevant passages, and for many calculations the retrieval returned the statements of other exercises rather than worked solutions ([below](#where-the-passages-came-from)).

<details>
<summary>The scores without and with RAG behind these changes</summary>

![Each model's score without and with RAG, on all questions, on each question type and on the questions with and without a figure](figures/rag-full/rag_scores.png)

<sub><i>Hollow dot: score without RAG; filled dot: with RAG. The question types are those of the question database ([benchmark.md](../benchmark.md#the-exams)).</i></sub>

For Gemma and Apertus the long lines are on the explanations, the multiple-choice questions and the questions without a figure in the prompt. On the explanations Gemma rises from 28.9% to 49.0% and Apertus from 53.9% to 71.0%. DeepSeek and Qwen start higher and change less. On the calculations and the questions with a figure the dots of DeepSeek, Qwen and Apertus lie close together, and Gemma's score falls.

</details>

## Three questions whose answer is in the material

Eight documents of the corpus contain part of the solution of three explanation questions, two of Verkehrsplanung and one of Wasserbau. These solutions are definitions taught in the lecture, which a student would also have in their notes, so the documents were kept. Each of the three questions got one or two passages from them, and every model scores far higher on them with RAG: DeepSeek from 43% to 80%, Qwen from 20% to 73%, Gemma from 5% to 50% and Apertus from 8% to 75%.

Without these three questions, the gain on the explanations is +3.5 pp for DeepSeek (+0.4 to +6.5), +3.5 for Qwen (−0.8 to +8.1), +19.5 for Gemma (+10.8 to +29.1) and +15.0 for Apertus (+7.8 to +22.3). The gain stays significant for DeepSeek, Gemma and Apertus, while Qwen's interval includes zero with or without these questions, and for DeepSeek and Qwen about a third of their gain on the explanations came from these three questions.

## Better answers or better wording

On the explanations, the grader compares the answer with a solution that often uses the course's own terms, so an answer could score higher only because it borrows the wording of the passages. As an exploratory review of selected examples, 30 pairs of answers were compared blind. A pair is one model's two answers to the same explanation or multiple-choice question in the same run, without and with RAG. The pairs were selected by the grader's gain: 24 pairs, six per model, in which the grader had given the answer with RAG at least a quarter of the question's points more, and 6 in which it had given no more. Pairs with a garbled answer and the three questions whose answer is in the material were left out. Each pair was shown in a random order, without the grader's points and with the mentions of the passages masked, but the masking was incomplete: 10 of the 30 answers with RAG gave themselves away by naming the material.

| What the grader did | Pairs | With RAG better on substance | With RAG better: gives the course's own list or definition | Neither better | Without RAG better |
|---|---|---|---|---|---|
| Gave the answer with RAG at least a quarter of the points more | 24 | 13 | 6 | 5 | 0 |
| Gave it no more points | 6 | 0 | 0 | 6 | 0 |

<sub><i>Better on substance: more correct or complete in a way any expert would accept. The course's own list or definition: where the other answer gives a defensible one that is not what the course teaches.</i></sub>

In 13 of the 24 pairs that the grader scored higher, the answer with RAG named a correct item where the other named a wrong one, or covered a point the other missed. In 2 of these 13, both Gemma's, the answer without RAG had run into a phrase repeated hundreds of times, which the filter for garbled answers had missed, so there the answer with RAG was better because the other one broke down. In 6 it gave the course's own list or definition, and in 5 the comparison found no difference, so there the grader may have rewarded wording. Each draft verdict was then checked by hand on a review sheet that shows the pair with its question, solution, rubric and the draft verdict, and all 30 were confirmed.

## By exam

![Change in score with RAG per exam and model, with its 95% confidence interval](figures/rag-full/rag_by_exam.png)

<sub><i>Exams sorted by the mean change of the four models. Framed: the interval excludes zero.</i></sub>

The three exams at the top, Verkehrsplanung, Hydrology and Geologie, have the most explanations and multiple-choice questions, and every model scores higher on them with RAG. On the six exams from Geodätische Messtechnik down, which have at most five explanations or multiple-choice questions each, the changes go both ways: 8 of the 24 intervals exclude zero, four gains and four losses, and Gemma loses on all six exams. With three to five problems in most exams, these cells are best read together rather than one by one.

## What RAG costs

| Model | Prompt tokens, without → with | Seconds per answer, without → with | First request timed out, without → with |
|---|---|---|---|
| DeepSeek V4.1 Flash | 984 → 2,611 | 98 → 85 | 102 → 85 |
| Qwen 3.6 35B | 1,097 → 2,777 | 86 → 88 | 25 → 25 |
| Gemma 4 31B | 856 → 2,633 | 20 → 19 | 124 → 162 |
| Apertus v1.5 70B | 1,940 → 4,001 | 14 → 21 | 88 → 167 |

<sub><i>Prompt tokens and seconds: medians per answer, all requests included. Timed out: of 1,205 answers per model and configuration.</i></sub>

With the passages, the median prompt per answer, counting all its requests, is 1,600 to 2,100 tokens longer, but the time per answer barely changes for DeepSeek, Qwen and Gemma. Apertus's first request times out almost twice as often with RAG, mostly on calculations, and although the continuation finishes most of these answers, 45 remain unfinished against 24 without RAG.

## Gemma's garbled answers

Some of Gemma's answers end in garbled text: a phrase repeated until the limit, letters of other scripts, or broken words. It appears in every experiment, and no sampling setting made it rarer in a pilot ([runs/README.md](../../runs/README.md)); that it comes from the server's deployment is a hypothesis. In these runs it was more frequent in the RAG configuration: 210 of Gemma's 1,205 answers were garbled with RAG against 116 without, a difference of 7.8 pp (+4.3 to +11.6). Both configurations ran at the same time on the same server, which points to the passages, but the experiment does not separate their length from their content. On the calculations, Gemma's answers that stayed coherent also scored lower with RAG (26.5% against 29.5%), but this subset is selected after generation and cannot show why.

## Where the passages came from

157 of the 230 documents supplied at least one passage. In six of the ten courses the main source was a student's summary or notes, which supplied a fifth to a third of the course's passages. Exercise sheets are worded like exam questions, so the retrieval ranks them high, and in Hydraulik and Stahlbeton almost all the passages taken from exercise sheets were the statements of other exercises, not their solutions: 101 of Hydraulik's 135 passages and 31 of Stahlbeton's 80. On these two exams no model's score changed by more than 4 pp. The models do read the passages: DeepSeek and Qwen mention a passage by its number in the reasoning of 430 and 936 of their 1,205 answers with RAG.

## The pilot

Before the full run, a pilot on 27 November tested RAG on the 35 questions of Baustatik I and II, three runs, with a smaller corpus of mostly students' summaries and a first version of the retrieval. DeepSeek rose from 80.9% to 84.0%, Qwen from 52.6% to 56.8% and Gemma from 28.2% to 32.4%, while Apertus stayed at about 6%. The two exams have only six problems, so none of these differences was statistically significant, and on the full run only DeepSeek scores higher on both Baustatik exams. The pilot also changed the retrieval: it had searched with the problem's introduction before every question, which gave 13 of the 35 questions the same passages as another question of their problem, so the full run also searches with the question alone.

## Limits

- **Post-hoc groupings.** The question types and the split by figure were chosen after seeing the results per exam. They follow fields of the question database and were not tuned, but other exams are needed to confirm them.
- **Many intervals.** The page reports more than 80 intervals, none adjusted for the number of comparisons, so the analysis by group and by exam is exploratory, and a single interval near zero, such as DeepSeek's or Qwen's over all questions, is weak evidence on its own.
- **The review of 30 pairs** is exploratory: the pairs were selected by the grader's gain, the masking was incomplete, and the check by hand confirmed draft verdicts rather than judging the pairs independently.
- **The material.** Tables, formulas and scans are lost when the documents are converted to text, and the prompt introduces the passages as students' summaries although many come from exercise sheets and lectures.
- **The grader** is DeepSeek, which also grades its own answers, and the converted problems have not yet been reviewed against the original exams ([benchmark.md](../benchmark.md#limits)).

## How to reproduce

[`runs/2026-11-27_rag_corpus.py`](../../runs/2026-11-27_rag_corpus.py) builds the corpus's manifest, [`retrieval.py`](../../retrieval.py) retrieves the passages, and [`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh) answers, grades and compares both configurations (runs 1 to 3, then runs 4 and 5 with `RUNS=5`). [`runs/2026-11-26_rag_pilot_compare.py`](../../runs/2026-11-26_rag_pilot_compare.py) computes the scores and intervals of every group, [`runs/2026-11-27_rag_pilot_details.py`](../../runs/2026-11-27_rag_pilot_details.py) the costs, the runs, the garbled answers and the sources of the passages, [`runs/2026-11-28_rag_full_checks.py`](../../runs/2026-11-28_rag_full_checks.py) the three questions, and [`runs/2026-11-28_rag_full_figures.py`](../../runs/2026-11-28_rag_full_figures.py) draws the charts. [`runs/2026-11-29_rag_hand_check.py`](../../runs/2026-11-29_rag_hand_check.py) samples and shows the 30 pairs of the blind comparison; the pairs contain exam text and stay on our computers.

The numbers on this page include four answers of DeepSeek that were first left without a grade and were graded on 10 December with more attempts and tokens. They lowered DeepSeek's change over all questions from +2.9 to +2.6 pp, and its interval, which had excluded zero, now just includes it.
