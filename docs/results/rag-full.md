# Course-material excerpts (RAG) on ten civil engineering exams

This page reports whether passages of a course's study material improve the models' scores on our exam benchmark. Each model answered every question in two conditions that differ in one thing only: in one, the question comes alone; in the other, five short excerpts of the course's material come with it, found by searching that material for the question. This is retrieval-augmented generation (RAG), described in [rag.md](../harnesses/rag.md). Students prepare for these exams with the same kind of material, so the excerpts give the models part of what a student would have studied. The comparison ran from 27 to 29 November 2026 on the ten exams of the benchmark's third version ([baseline v3](benchmark-v3.md)), after a [pilot](rag-pilot.md) on two of them.

**In short.** Over all ten exams, the excerpts raise every model's score a little, by 1.4 to 3.2 percentage points; for DeepSeek, Qwen and Apertus this gain is distinguishable from chance, for DeepSeek and Qwen only just, and for Gemma it is not. The gain is largest, and only clear, on the parts whose question is text only: there, every model scores 4.5 to 21.7 percentage points higher, while on the parts whose question shows a figure, which include almost all calculations, no model gains measurably and Gemma loses. By kind of part, the explanations and the choices (true/false or multiple choice) gain, partly because the material contains the answer to three of them, and the calculations show no clear gain. In a blind comparison of 24 pairs of answers that the grader scored higher with the excerpts, the answer with the excerpts was the better one in 19, in none only by its wording, and in the other 5 the comparison saw no difference. These splits were made after seeing the results, so they still need to be confirmed on other exams. The excerpts make each request 1,600 to 2,100 tokens longer, make Apertus run out of time almost twice as often and make Gemma's answers garbled more often.

## Setup

**The bench** consists of ten written exams of ETH Zurich's civil engineering department: Baustatik I and II (structural analysis), Stahlbeton I und II (reinforced concrete), Geodätische Messtechnik (geodetic measurement), Geologie und Petrographie (geology and petrography), Grundbau (foundation engineering), Hydraulik (hydraulics), Hydrology, Verkehrsplanung (transport planning) and Wasserbau (hydraulic engineering). They are split into 86 problems and 241 parts. A part is a sub-question that the student answers and the grader scores, and a problem groups the parts that share a setting. The problems are still unreviewed drafts, so the scores are preliminary.

**Kinds of part.** The question database records what each part asks for, and this page groups the parts by it: 77 ask for an explanation in words, 22 for a choice (true/false or multiple choice), 123 for a calculation, worked out numerically or symbolically, and 19 for a drawing, which the models describe in words. A part that asks for several of these counts as a calculation if one of them is a calculation; the other mixed parts all include a drawing and count as drawings. The parts are also grouped by whether their question shows a figure, such as a sketch of a structure, a map or a diagram: 146 do and 95 are text only. The two groupings overlap, since 108 of the 123 calculations show a figure and 58 of the 77 explanations do not.

**Four models were tested:** DeepSeek V4.1 Flash 1017, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B. In both conditions, a model answers each part on its own, sees the question's figures, and may write up to 48,000 tokens. DeepSeek and Qwen run on one server with 590 seconds per request, and Gemma and Apertus on another that stops requests at 300 seconds, so they get 290. A request cut off at the time limit gets one more request that hands over the unfinished work and asks for the answer ([continuation](../harnesses/continuation.md)). Both conditions ran at the same time, so that the servers' speed affected them alike, and each answered every part five times (five runs).

**The excerpts** come from 230 documents of the ten courses, almost all from baugis, the department's collection of study material shared by students: roughly 130 students' summaries and notes, 86 exercise sheets or their solutions, and 16 lectures, lecture slides or aid sheets. Past exams were left out, and every document was compared with the questions and solutions of the ten exams. Documents that contain a question, or the solutions of several parts, were left out. Eight documents that contain part of the solution of one or two parts, a definition taught in the lecture, were kept ([see below](#three-parts-whose-answer-is-in-the-material)). For each part, the search returns the five passages of about 1,000 characters that best match the question's text, at most two from one downloaded file, by combining word matching (BM25) with semantic similarity (embeddings; see [rag.md](../harnesses/rag.md#retrieval)). The excerpts were retrieved once and were the same in every run.

**Grading and scores.** DeepSeek V4.1 Flash 1017 grades every answer against the solution and its grading scheme and sees the question's figures, as in v3. A model's score is the share of the maximum points it earned over all parts and runs, and changes are given in percentage points ("points" below). Each change has a 95% interval from a bootstrap over the problems: it shows how much the change depends on which problems happen to be in the bench, and it does not include the variation between runs. When the interval excludes zero, the change is unlikely to come from the choice of problems alone.

## Over all exams

| Model | Without excerpts | With excerpts | Change | 95% interval | Change in each run |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 83.9 | 86.7 | +2.9 | +0.2 to +5.7 | +3.6, +1.3, +1.7, +2.4, +5.5 |
| Qwen 3.6 35B | 66.3 | 69.0 | +2.7 | +0.2 to +5.3 | +0.1, +5.2, +2.9, +2.2, +3.0 |
| Gemma 4 31B | 27.5 | 28.9 | +1.4 | −1.5 to +5.2 | −0.4, −0.4, +4.2, −2.6, +6.4 |
| Apertus v1.5 70B | 17.7 | 21.0 | +3.2 | +1.0 to +6.0 | +3.0, +1.4, +4.1, +2.1, +5.7 |

<sub><i>Score in % of the maximum points of the 241 parts. The change is computed before rounding.</i></sub>

DeepSeek, Qwen and Apertus score higher with the excerpts in every run, and Gemma in two runs of five. The change is the balance of many parts moving both ways: for each model, the excerpts raise the score of 52 to 83 parts by more than 5% of their maximum points and lower it on 30 to 59.

## By kind of part

![Each model's score without and with the excerpts, on all parts, on each kind of part and on the parts with and without a figure in the question](figures/rag-full/rag_scores.png)

The first chart shows each model's score without the excerpts (hollow dot) and with them (filled dot), on all parts, on each kind of part and on the parts whose question shows a figure or not. For Gemma and Apertus, the long lines are on the explanations, the choices and the parts without a figure: on the explanations, Gemma rises from 28.9% to 49.0% and Apertus from 53.9% to 71.0%. DeepSeek and Qwen, which start higher, move less: DeepSeek by 2 to 6 points on every group, and Qwen most on the parts without a figure, from 81.8% to 90.0%. On the calculations and on the parts with a figure, the dots of DeepSeek, Qwen and Apertus lie close together, and Gemma's score falls.

![Change in score with the excerpts per kind of part and model, with its 95% interval](figures/rag-full/rag_by_group.png)

The second chart gives the same changes with their 95% intervals, and its last two blocks split the explanations and the calculations by figure. On the explanations, the intervals of DeepSeek, Gemma and Apertus exclude zero, and Qwen's only just includes it (−1.0 to +11.9). The 22 choices gain as well, by 4.5 to 18.4 points, and for Qwen and Gemma the interval excludes zero; since a ticked option cannot earn points for its wording, wording alone cannot explain the gain. On the calculations, only Gemma's change excludes zero, a loss of 3.7 points that is not only due to its garbled answers ([see below](#gemmas-garbled-answers)). Split by figure, every model gains on the parts without a figure, by 4.5 to 21.7 points, and none gains measurably on those with one. Within the explanations, Qwen, Gemma and Apertus gain clearly only when the question has no figure, by 8.1 to 25.7 points, while DeepSeek gains about as much with a figure (+4.5) as without (+5.7). The 15 calculations without a figure lean towards a gain for every model, with intervals that include zero. Because the calculations carry 624 of the 832 exam points, the change over all parts stays small.

Why the parts with a figure do not gain is not established. One possible reason is that the search uses only the text of the question, so a question whose content lies mostly in its figure finds less fitting excerpts. In Hydraulik and Stahlbeton, many of the excerpts for the calculations are also the statements of other exercises rather than their solutions ([see below](#where-the-excerpts-came-from)).

## Three parts whose answer is in the material

Eight documents of the material contain part of the solution of three parts that ask for an explanation: Verkehrsplanung 4.a and 5.d and Wasserbau 1.13. Their solutions are definitions taught in the lecture, which a student would also have in their notes, so the documents were kept. Each of these parts got one or two excerpts from them, and every model scores far higher on the three parts with the excerpts: DeepSeek from 43% to 80%, Qwen from 20% to 73%, Gemma from 5% to 50% and Apertus from 8% to 75%.

Without these three parts, the gain on the explanations is +3.5 points for DeepSeek (+0.4 to +6.5), +3.5 for Qwen (−0.8 to +8.1), +19.5 for Gemma (+10.8 to +29.1) and +15.0 for Apertus (+7.8 to +22.3). The gain holds for DeepSeek, Gemma and Apertus, and Qwen's interval now includes zero; for DeepSeek and Qwen, about a third of their gain on the explanations came from these three parts.

## Are the gains better answers?

On the explanations, the grader compares the answer with a solution that often uses the course's own terms, so an answer could score higher with the excerpts only because it borrows their wording. To check this, 30 pairs of answers to parts that ask for an explanation or a choice were compared blind. In each pair, one model answered the same part in the same run without and with the excerpts, and the two answers were shown in a random order, without the grader's points and with mentions of the excerpts masked. In 24 pairs, 6 per model, the grader had given the answer with the excerpts at least a quarter of the part's points more; in the other 6, it had given it no more. The three parts above and pairs with a garbled answer were left out. For each pair, the comparison named the better answer against the solution and what made the difference. The verdicts are drafts until they are checked by hand on a review sheet that shows each pair with its question, solution and grading scheme.

| What the grader did | Pairs compared | With the excerpts better: more correct or complete | With the excerpts better: gives the course's list or definition | Neither answer better | Without the excerpts better |
|---|---|---|---|---|---|
| Gave the answer with excerpts at least a quarter of the points more | 24 | 13 | 6 | 5 | 0 |
| Gave the answer with excerpts no more points | 6 | 0 | 0 | 6 | 0 |

<sub><i>More correct or complete: in a way any expert would accept. The course's list or definition: where the other answer gives a different one that is defensible but not what the course teaches.</i></sub>

In none of the 30 pairs was the difference only one of wording. In 13 of the 24 pairs that the grader scored higher with the excerpts, the answer with the excerpts was better on substance: it named a correct item where the other named a wrong one, or covered a point the other missed. In 4 of these 13, the answer without the excerpts had broken down into repeated text, answered a question of its own or asked for the question, although the detector of garbled answers had not flagged it. In 6 pairs, the answer with the excerpts gave the course's own list or definition, for example its three problems of surveys, where the other gave a different list that is defensible but not the course's. In the other 5, the grader saw a gain that the comparison did not; there, a difference in wording may be what the grader rewarded. In the 6 pairs where the grader saw no gain, the comparison found none either. The comparison was blind as far as possible, but 10 of the 30 answers with the excerpts gave themselves away by naming the material, and 30 pairs are a small sample.

## By exam

![Change in score with the excerpts per exam and model, with its 95% interval](figures/rag-full/rag_by_exam.png)

The chart gives the change for each exam and model with its interval; a frame marks the changes whose interval excludes zero. The three exams at the top, Verkehrsplanung, Hydrology and Geologie, have the largest share of explanation and choice parts, and all four models score higher on them with the excerpts, except DeepSeek on Hydrology, where it already scored 98%. On Verkehrsplanung, part of the gain comes from the two parts whose answer is in the material; without them, the models still gain 5.7 to 12.7 points. On the six exams made mostly of calculations, from Geodätische Messtechnik down, the changes go both ways, and Gemma loses on all six. Eight of these 24 changes have intervals that exclude zero, four gains and four losses. With only 3 to 5 problems in most exams, a bootstrap over the problems gives unreliable intervals, so these cells are best read together rather than one by one.

The pilot had found DeepSeek, Qwen and Gemma 3 to 4 points higher with the excerpts on the two Baustatik exams. Here only DeepSeek scores higher on both, by 8.8 and 3.6 points, with intervals that include zero, while Qwen changes by −1.8 and +1.2 points and Gemma by −0.7 and −6.9. The pilot used other excerpts, since the material and the search changed in between, and its six problems were too few to show an effect of that size.

## What the excerpts cost

| Model | Prompt tokens without | Prompt tokens with | Seconds without | Seconds with | Time-outs without | Time-outs with |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 984 | 2,611 | 98 | 85 | 102 | 85 |
| Qwen 3.6 35B | 1,097 | 2,777 | 86 | 88 | 25 | 25 |
| Gemma 4 31B | 856 | 2,633 | 20 | 19 | 124 | 162 |
| Apertus v1.5 70B | 1,940 | 4,001 | 14 | 21 | 88 | 167 |

<sub><i>Prompt tokens and seconds: medians per answer, all requests included. Time-outs: answers whose first request was cut off at the time limit, of 1,205 per model and condition (1,204 for Apertus with excerpts, see [How the run went](#how-the-run-went)).</i></sub>

The excerpts add 1,600 to 2,100 tokens to each answer's prompt. DeepSeek took less time per answer with them and Qwen about the same, but in the pilot both were slower, so time is not clearly affected. Apertus's first request runs out of time nearly twice as often with the excerpts, almost always on calculations; the continuation finishes most of these answers, but 45 stay unfinished against 24 without excerpts.

## Gemma's garbled answers

Some of Gemma's answers end in garbled text: a phrase repeated until the limit, letters of other scripts, or broken words. With the excerpts, 210 of its 1,205 answers are garbled, against 116 without, a rise of 7.8 percentage points (95% interval +4.3 to +11.6 over the problems). The pilot showed the same direction on fewer answers. Both conditions ran at the same time on the same server, so the excerpts are the likely cause, through their length or their content. The garbling rises on every kind of part: from 36 to 73 of 615 answers on the calculations, and from 70 to 117 of 495 on the explanations and choices. On the calculations, Gemma's answers that stay coherent also score lower with the excerpts (26.5% against 29.5%), so its loss there is not only due to garbling.

## Where the excerpts came from

| Course | Parts | Documents that supplied excerpts | Main source | Its share |
|---|---|---|---|---|
| Baustatik I | 12 | 7 of 9 | a student's summary of both Baustatik courses | 37% |
| Baustatik II | 23 | 11 of 16 | the same summary | 32% |
| Geodätische Messtechnik | 11 | 9 of 10 | a student's notes of the lectures | 33% |
| Geologie und Petrographie | 34 | 9 of 10 | two students' summaries | 32% |
| Grundbau | 24 | 11 of 11 | model solutions of the course's exercises | 34% |
| Hydraulik | 27 | 23 of 37 | two collections of exercises: old exercises with their solutions, and the exercise series | 40% each |
| Hydrology | 38 | 13 of 20 | a student's summary | 24% |
| Stahlbeton I und II | 16 | 25 of 59 | the exercise series, downloaded together with their solutions | 40% |
| Verkehrsplanung | 31 | 31 of 37 | lecture slides and exercises | 32% |
| Wasserbau | 25 | 20 of 24 | a student's summary | 21% |

<sub><i>Main source: the downloaded file or collection that supplied the most excerpts for the course, and its share of the course's excerpts (five per part). At most two excerpts per part come from one download, so no share can exceed 40%.</i></sub>

157 of the 230 documents supplied at least one of the 1,205 excerpts. Exercise sheets are worded like exam questions, so the search ranks them high. In Hydraulik and Stahlbeton, almost all the excerpts taken from exercise sheets are the statements of other exercises, not their solutions: 101 of Hydraulik's 135 excerpts and 31 of Stahlbeton's 80. With the excerpts, no model's score on these two exams changed by more than 4 points. In Grundbau, where DeepSeek and Qwen gained, a third of the excerpts came from model solutions.

The models do use the excerpts: DeepSeek and Qwen, whose reasoning is recorded, mention an excerpt by its number in the reasoning of 430 and 936 of their 1,205 answers with excerpts; the same kind of number appears in 25 and 30 of their answers without excerpts, where it cannot refer to one.

## Limits

- The groupings by kind of part and by figure were chosen after seeing the results per exam. They follow fields of the question database and were not tuned, but they were not planned either. Rerunning the same 241 parts cannot confirm them; other exams can, or groupings fixed before the next comparison.
- The page reports more than 80 intervals (four models on all parts, on ten exams and on ten groups of parts). About four of them would exclude zero by chance alone, so a single interval that only just excludes zero, such as DeepSeek's or Qwen's over all parts, is weak evidence on its own.
- The blind comparison found no gain that came from wording alone, but in 6 of its 24 pairs the gain came from the course's own content, in 5 it saw no reason for the grader's gain, and 30 pairs are a small sample. Its verdicts have not been checked by hand yet.
- The grader, DeepSeek, also grades its own answers.
- Tables, formulas and scans are lost when the documents are turned into text, so part of the material, such as the tables of the Baustatik II aid sheets, never reaches the models. The search reads only the question's text, not its figures.
- The excerpts are introduced to the models as students' summaries, although many come from exercise sheets, lecture slides and aid sheets.

## Next steps

The parts whose question shows a figure, which include almost all calculations, did not gain. A search that also uses what the figure shows, for example through a short description of it, might find more fitting excerpts, and for calculations the search would need to find worked solutions rather than other exercises' statements, for example by handing over an exercise's solution together with its statement. The results can then be set beside those of the other harnesses on the same 241 parts.

## How the run went

Five answers affect the scores. One answer of Apertus with excerpts (Hydraulik 4.d, run 1) counts as 0: its first request ran out of time, and the reply handed over for the continuation contained the text `<image>`, which the server takes for an image that was not sent and therefore refuses. Four answers of DeepSeek to Stahlbeton never got a valid grade and are left out: three with excerpts (3.c of run 4, 4.a and 4.b of run 5) and one without (4.b of run 2).

[`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh) ran runs 1 to 3 from 27 November (commit `93bb3e1`) and runs 4 and 5 from 28 November (commit `7a3dacc`). Runs 1 to 3 alone gave changes of +1.1 to +2.8 points over all parts, with only Apertus's interval excluding zero (the version of this page in commit `25dacf1`); runs 4 and 5 moved the changes over all parts by about half a point at most and narrowed their intervals, while some changes per exam moved by several points. [`runs/2026-11-26_rag_pilot_compare.py`](../../runs/2026-11-26_rag_pilot_compare.py) computes the scores and intervals of every group, [`runs/2026-11-27_rag_pilot_details.py`](../../runs/2026-11-27_rag_pilot_details.py) the costs, the garbled answers and the sources of the excerpts, [`runs/2026-11-28_rag_full_checks.py`](../../runs/2026-11-28_rag_full_checks.py) the three parts and Gemma's interval, and [`runs/2026-11-28_rag_full_figures.py`](../../runs/2026-11-28_rag_full_figures.py) draws the charts. [`runs/2026-11-29_rag_hand_check.py`](../../runs/2026-11-29_rag_hand_check.py) draws the 30 pairs of the blind comparison, shows them, counts the verdicts and writes the review sheet; the pairs, the sheet and the verdicts contain exam text and stay on our computers.
