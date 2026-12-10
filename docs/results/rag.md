# Course excerpts (RAG)

This page reports whether passages of a course's study material raise the models' scores. Each model answered every part of the ten exams in two conditions that differ in one thing only: in one, the question comes alone, and in the other, five short excerpts of the course's material come with it, found by searching that material for the question. This is retrieval-augmented generation (RAG), and [harnesses.md](../harnesses.md#course-excerpts-rag) describes the corpus and the search. Students prepare for these exams with the same kind of material, so the excerpts give the models part of what a student would have studied.

**In short.** Over all ten exams the excerpts raise every model's score a little, by 1.4 to 3.2 points. For Qwen and Apertus the interval excludes zero, for DeepSeek it only just includes it, and for Gemma the gain cannot be told from chance. The gain is large and clear on the parts whose question is text only, 4.5 to 21.7 points, while on the parts whose question shows a figure, which include almost all calculations, no model gains measurably and Gemma loses. In a blind comparison of 30 answer pairs, the answer with the excerpts was better in substance in 13 of the 24 pairs it scored higher and gave the course's own list or definition in 6, while in 5 the grader may have rewarded wording; these verdicts are not checked by hand yet. The excerpts make each request 1,600 to 2,100 tokens longer, make Apertus run out of time more often and make Gemma's answers garbled more often.

## Setup

The four models answered the 241 parts of the ten exams in five runs of each condition, all with the continuation: without the excerpts (`bare+continue`) and with them (`bare+continue+rag-courses`), with both conditions running at the same time on the same servers, from 27 to 29 November. The excerpts come from 230 documents of the ten courses, retrieved once before the run, so every run gave a part the same five excerpts. A score is the share of the maximum points over all parts and runs, and each change has a 95% interval from a paired bootstrap over the 86 problems ([benchmark.md](../benchmark.md#scores-and-intervals)).

## Over all exams

| Model | Without excerpts | With excerpts | Change | 95% interval | Change in each run |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 83.7 | 86.4 | +2.6 | −0.1 to +5.5 | +3.6, +2.0, +1.7, +2.5, +3.5 |
| Qwen 3.6 35B | 66.3 | 69.0 | +2.7 | +0.2 to +5.3 | +0.1, +5.2, +2.9, +2.2, +3.0 |
| Gemma 4 31B | 27.5 | 28.9 | +1.4 | −1.5 to +5.2 | −0.4, −0.4, +4.2, −2.6, +6.4 |
| Apertus v1.5 70B | 17.7 | 21.0 | +3.2 | +1.0 to +6.0 | +3.0, +1.4, +4.1, +2.1, +5.7 |

<sub><i>Score in % of the maximum points of the 241 parts, five runs. The change is computed before rounding.</i></sub>

DeepSeek, Qwen and Apertus score higher with the excerpts in all five runs, and Gemma in two. The totals hide changes in both directions: for each model, the excerpts raise 52 to 83 parts by more than 5% of their points and lower 29 to 59.

## By kind of part

![Each model's score without and with the excerpts, on all parts, on each kind of part and on the parts with and without a figure in the question](figures/rag-full/rag_scores.png)

<sub><i>Hollow dot: score without the excerpts; filled dot: with them. The kinds of part are those of the question database ([benchmark.md](../benchmark.md#the-exams)).</i></sub>

For Gemma and Apertus the long lines are on the explanations, the choices and the parts without a figure. On the explanations Gemma rises from 28.9% to 49.0% and Apertus from 53.9% to 71.0%. DeepSeek and Qwen start higher and move less. On the calculations and the parts with a figure the dots of DeepSeek, Qwen and Apertus lie close together, and Gemma's score falls.

![Change in score with the excerpts per kind of part and model, with its 95% interval](figures/rag-full/rag_by_group.png)

<sub><i>The same changes with their intervals. The last two blocks split the explanations and the calculations by whether the question shows a figure.</i></sub>

Every model gains on the 95 parts without a figure, by 4.5 to 21.7 points, and none gains measurably on the 146 with one, where Gemma loses 3.2 points. The calculations carry 624 of the 832.5 points and show no clear gain except Gemma's loss of 3.7 points. The 22 choices gain as well, clearly for Qwen and Gemma, and since a ticked option cannot earn points for its wording, wording alone cannot explain that gain. Why the parts with a figure do not gain is not established. The search reads only the question's text, so a question whose content lies mostly in its figure may find less fitting excerpts, and for many calculations the search returned the statements of other exercises rather than worked solutions ([below](#where-the-excerpts-came-from)).

## Three parts whose answer is in the material

Eight documents of the corpus contain part of the solution of three explanation parts, two of Verkehrsplanung and one of Wasserbau. These solutions are definitions taught in the lecture, which a student would also have in their notes, so the documents were kept. Each of the three parts got one or two excerpts from them, and every model scores far higher on them with the excerpts: DeepSeek from 43% to 80%, Qwen from 20% to 73%, Gemma from 5% to 50% and Apertus from 8% to 75%.

Without these three parts, the gain on the explanations is +3.5 points for DeepSeek (+0.4 to +6.5), +3.5 for Qwen (−0.8 to +8.1), +19.5 for Gemma (+10.8 to +29.1) and +15.0 for Apertus (+7.8 to +22.3). The gain stays clear for DeepSeek, Gemma and Apertus, while Qwen's interval includes zero with or without these parts, and for DeepSeek and Qwen about a third of their gain on the explanations came from these three parts.

## Better answers or better wording

On the explanations, the grader compares the answer with a solution that often uses the course's own terms, so an answer could score higher only because it borrows the wording of the excerpts. To check this, 30 pairs of answers were compared blind: in each pair one model answered the same explanation or choice part in the same run without and with the excerpts, shown in a random order, without the grader's points and with mentions of the excerpts masked. In 24 pairs the grader had given the answer with the excerpts at least a quarter of the part's points more, and in 6 no more.

| What the grader did | Pairs | With excerpts better on substance | With excerpts better: gives the course's own list or definition | Neither better | Without excerpts better |
|---|---|---|---|---|---|
| Gave the answer with excerpts at least a quarter of the points more | 24 | 13 | 6 | 5 | 0 |
| Gave it no more points | 6 | 0 | 0 | 6 | 0 |

<sub><i>Better on substance: more correct or complete in a way any expert would accept. The course's own list or definition: where the other answer gives a defensible one that is not what the course teaches.</i></sub>

In 13 of the 24 pairs that the grader scored higher, the answer with the excerpts named a correct item where the other named a wrong one or covered a point the other missed. In 6 it gave the course's own list or definition, and in 5 the comparison saw no difference, so there the grader may have rewarded wording. The verdicts are drafts until they are checked by hand on a review sheet that shows each pair with its question, solution and rubric, and 10 of the 30 answers with excerpts gave themselves away by naming the material.

## By exam

![Change in score with the excerpts per exam and model, with its 95% interval](figures/rag-full/rag_by_exam.png)

<sub><i>Exams sorted by the mean change of the four models. Framed: the interval excludes zero.</i></sub>

The three exams at the top, Verkehrsplanung, Hydrology and Geologie, have the most explanations and choices, and every model scores higher on them with the excerpts. On the six exams made mostly of calculations, from Geodätische Messtechnik down, the changes go both ways: 8 of the 24 intervals exclude zero, four gains and four losses, and Gemma loses on all six exams. With three to five problems in most exams, these cells are best read together rather than one by one.

## What the excerpts cost

| Model | Prompt tokens, without → with | Seconds per answer, without → with | First request cut off at the time limit, without → with |
|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 984 → 2,611 | 98 → 85 | 102 → 85 |
| Qwen 3.6 35B | 1,097 → 2,777 | 86 → 88 | 25 → 25 |
| Gemma 4 31B | 856 → 2,633 | 20 → 19 | 124 → 162 |
| Apertus v1.5 70B | 1,940 → 4,001 | 14 → 21 | 88 → 167 |

<sub><i>Prompt tokens and seconds: medians per answer, all requests included. Cut off: of 1,205 answers per model and condition.</i></sub>

The excerpts add 1,600 to 2,100 tokens to each answer's prompt, but the time per answer barely changes for DeepSeek, Qwen and Gemma. Apertus's first request runs out of time almost twice as often with them, mostly on calculations, and although the continuation finishes most of these answers, 45 stay unfinished against 24 without the excerpts.

## Gemma's garbled answers

Some of Gemma's answers end in garbled text: a phrase repeated until the limit, letters of other scripts, or broken words. It appears in every experiment and most likely comes from its server, since no sampling setting made it rarer in a pilot ([runs/README.md](../../runs/README.md)), but the excerpts make it more frequent: 210 of its 1,205 answers are garbled with them against 116 without, a rise of 7.8 points (+4.3 to +11.6). Both conditions ran at the same time on the same server, so the excerpts are the likely cause, through their length or their content. On the calculations, Gemma's answers that stay coherent also score lower with the excerpts (26.5% against 29.5%), so its loss there is not only the garbling.

## Where the excerpts came from

157 of the 230 documents supplied at least one excerpt. In six of the ten courses the main source was a student's summary or notes, which supplied a fifth to a third of the course's excerpts. Exercise sheets are worded like exam questions, so the search ranks them high, and in Hydraulik and Stahlbeton almost all the excerpts taken from exercise sheets were the statements of other exercises, not their solutions: 101 of Hydraulik's 135 excerpts and 31 of Stahlbeton's 80. On these two exams no model's score changed by more than 4 points. The models do read the excerpts: DeepSeek and Qwen mention an excerpt by its number in the reasoning of 430 and 936 of their 1,205 answers with excerpts.

## The pilot

Before the full run, a pilot on 27 November tested the excerpts on the 35 parts of Baustatik I and II, three runs, with a smaller corpus of mostly students' summaries and a first version of the search. DeepSeek rose from 80.9% to 84.0%, Qwen from 52.6% to 56.8% and Gemma from 28.2% to 32.4%, while Apertus stayed at about 6%. The two exams have only six problems, so none of these differences could be told from chance, and on the full run only DeepSeek scores higher on both Baustatik exams. The pilot also changed the search: it had searched with the problem's introduction before every question, which gave 13 of the 35 parts the same excerpts as another part of their problem, so the full run searches with the question alone as well. Its full report is in the [archive](../archive/rag-pilot.md).

## Limits

- **Groupings after the fact.** The kinds of part and the split by figure were chosen after seeing the results per exam. They follow fields of the question database and were not tuned, but other exams are needed to confirm them.
- **Many intervals.** The page reports more than 80 intervals, so about four of them would exclude zero by chance alone, and a single interval near zero, such as DeepSeek's or Qwen's over all parts, is weak evidence on its own.
- **The blind comparison** covers 30 pairs, and its verdicts have not been checked by hand.
- **The material.** Tables, formulas and scans are lost when the documents are turned into text, and the excerpts are introduced as students' summaries although many come from exercise sheets and lectures.
- **The grader** is DeepSeek, which also grades its own answers, and the problems are unreviewed drafts.

## How to reproduce

[`runs/2026-11-27_rag_corpus.py`](../../runs/2026-11-27_rag_corpus.py) builds the corpus's manifest, [`retrieval.py`](../../retrieval.py) retrieves the excerpts, and [`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh) answers, grades and compares both conditions (runs 1 to 3, then runs 4 and 5 with `RUNS=5`). [`runs/2026-11-26_rag_pilot_compare.py`](../../runs/2026-11-26_rag_pilot_compare.py) computes the scores and intervals of every group, [`runs/2026-11-27_rag_pilot_details.py`](../../runs/2026-11-27_rag_pilot_details.py) the costs, the runs, the garbled answers and the sources of the excerpts, [`runs/2026-11-28_rag_full_checks.py`](../../runs/2026-11-28_rag_full_checks.py) the three parts, and [`runs/2026-11-28_rag_full_figures.py`](../../runs/2026-11-28_rag_full_figures.py) draws the charts. [`runs/2026-11-29_rag_hand_check.py`](../../runs/2026-11-29_rag_hand_check.py) draws and shows the 30 pairs of the blind comparison; the pairs contain exam text and stay on our computers.

The numbers on this page include four answers of DeepSeek that were first left without a grade and were graded on 10 December with more attempts and tokens. They lowered DeepSeek's change over all parts from +2.9 to +2.6 points, and its interval, which had excluded zero, now just includes it.
