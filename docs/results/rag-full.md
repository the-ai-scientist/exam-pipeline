# Course-material excerpts (RAG) on ten civil engineering exams

This page reports whether passages of a course's study material improve the models' scores on our exam benchmark. Each model answered every question in two conditions that differ in one thing only: in one, the question comes alone; in the other, five short excerpts of the course's material come with it, found by searching that material for the question. This is retrieval-augmented generation (RAG), described in [rag.md](../harnesses/rag.md). Students prepare for these exams with the same kind of material, so the excerpts give the models part of what a student would have studied. The comparison ran from 27 to 29 November 2026 on the ten exams of the benchmark's third version ([baseline v3](benchmark-v3.md)), after a [pilot](rag-pilot.md) on two of them.

**In short.** Over all ten exams, the excerpts raise every model's score a little, by 1.4 to 3.2 percentage points; for DeepSeek, Qwen and Apertus this gain is only just distinguishable from chance, and for Gemma it is not. On the questions answered in words, every model scores 5 to 20 percentage points higher, a gain unlikely to be chance for all four, partly because the material contains the answer to three of these parts. On the calculations, which carry three quarters of the exam points, no model gains measurably, and Gemma loses 3.7 percentage points. This split by kind of question was made after seeing the results, so it still needs to be confirmed on other exams. The excerpts make each request 1,600 to 2,100 tokens longer, make Apertus run out of time almost twice as often and make Gemma's answers garbled more often.

## Setup

**The bench** consists of ten written exams of ETH Zurich's civil engineering department: Baustatik I and II (structural analysis), Stahlbeton I und II (reinforced concrete), Geodätische Messtechnik (geodetic measurement), Geologie und Petrographie (geology and petrography), Grundbau (foundation engineering), Hydraulik (hydraulics), Hydrology, Verkehrsplanung (transport planning) and Wasserbau (hydraulic engineering). They are split into 86 problems and 241 parts. A part is a sub-question that the student answers and the grader scores, and a problem groups the parts that share a setting. The question database gives each part its maximum points and an answer type, which this page groups into three kinds of question: 99 parts answered in words (an explanation or a choice), 123 calculations (a derivation, worked out numerically or symbolically) and 19 drawings. The problems are still unreviewed drafts, so the scores are preliminary.

**Four models were tested:** DeepSeek V4.1 Flash 1017, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B. In both conditions, a model answers each part on its own, sees the question's figures, and may write up to 48,000 tokens. DeepSeek and Qwen run on one server with 590 seconds per request, and Gemma and Apertus on another that stops requests at 300 seconds, so they get 290. A request cut off at the time limit gets one more request that hands over the unfinished work and asks for the answer ([continuation](../harnesses/continuation.md)). Both conditions ran at the same time, so that the servers' speed affected them alike, and each answered every part five times (five runs).

**The excerpts** come from 230 documents of the ten courses, almost all from baugis, the department's collection of study material shared by students: roughly 130 students' summaries and notes, 86 exercise sheets or their solutions, and 16 lectures, lecture slides or aid sheets. Past exams were left out, and every document was compared with the questions and solutions of the ten exams. Documents that contain a question, or the solutions of several parts, were left out. Eight documents that contain part of the solution of one or two parts, a definition taught in the lecture, were kept ([see below](#three-parts-whose-answer-is-in-the-material)). For each part, the search returns the five passages of about 1,000 characters that best match the question, at most two from one downloaded file, by combining word matching (BM25) with semantic similarity (embeddings; see [rag.md](../harnesses/rag.md#retrieval)). The excerpts were retrieved once and were the same in every run.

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

## By kind of question

![Each model's score without and with the excerpts, on all parts, on the parts answered in words and on the calculations](figures/rag-full/rag_scores.png)

The first chart shows each model's score without the excerpts (hollow dot) and with them (filled dot), on all parts and on the two main kinds of question. On the parts in words, every model scores higher with the excerpts, and Gemma and Apertus gain most: Gemma rises from 26.7% to 46.3% and Apertus from 50.2% to 64.5%, while DeepSeek, already at 88.0%, reaches 93.5%. Measured against what each model was missing to a full score on these parts, DeepSeek recovers 46% of it and the other three 23% to 29%. On the calculations, the dots of DeepSeek, Qwen and Apertus almost coincide, and Gemma falls from 28.4% to 24.7%.

![Change in score with the excerpts per model, with its 95% interval, on all parts, on the parts answered in words and on the calculations](figures/rag-full/rag_by_type.png)

The second chart gives the same changes with their 95% intervals. On the parts in words, every interval excludes zero. On the calculations, the intervals of DeepSeek, Qwen and Apertus include zero, though DeepSeek's and Qwen's would allow a gain of up to 5 or 6 points, while Gemma's loss of 3.7 points (−5.9 to −1.5) is not only due to its garbled answers ([see below](#gemmas-garbled-answers)). Because the calculations carry 624 of the 832 exam points, the change over all parts (grey) stays small. On the 19 drawings, which both charts leave out, all four intervals include zero.

Why the calculations do not gain is not established. In Hydraulik and Stahlbeton, many of their excerpts come from exercise sheets, and these are mostly the statements of other exercises rather than their solutions ([see below](#where-the-excerpts-came-from)).

## Three parts whose answer is in the material

Eight documents of the material contain part of the solution of three parts answered in words: Verkehrsplanung 4.a and 5.d and Wasserbau 1.13. Their solutions are definitions taught in the lecture, which a student would also have in their notes, so the documents were kept. Each of these parts got one or two excerpts from them, and every model scores far higher on the three parts with the excerpts: DeepSeek from 43% to 80%, Qwen from 20% to 73%, Gemma from 5% to 50% and Apertus from 8% to 75%.

Without these three parts, the gain on the parts in words is +4.1 points for DeepSeek (+0.7 to +7.0), +3.8 for Qwen (+0.5 to +7.5), +19.2 for Gemma (+12.0 to +27.8) and +12.7 for Apertus (+6.7 to +19.4). The gain holds for all four models, but for DeepSeek and Qwen about a quarter of their gain on the parts in words came from these three parts.

## By exam

![Change in score with the excerpts per exam and model](figures/rag-full/rag_by_exam.png)

The chart gives the change for each exam and model; a frame marks the changes whose interval excludes zero. The three exams at the top, Verkehrsplanung, Hydrology and Geologie, have the largest share of parts in words, and all four models score higher on them with the excerpts, except DeepSeek on Hydrology, where it already scored 98%. On Verkehrsplanung, part of the gain comes from the two parts whose answer is in the material; without them, the models still gain 5.7 to 12.7 points. On the six exams made mostly of calculations, from Geodätische Messtechnik down, the changes go both ways, and Gemma loses on all six. Eight of these 24 changes have intervals that exclude zero, four gains and four losses. With only 3 to 5 problems in most exams, a bootstrap over the problems gives unreliable intervals, so these cells are best read together rather than one by one.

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

Some of Gemma's answers end in garbled text: a phrase repeated until the limit, letters of other scripts, or broken words. With the excerpts, 210 of its 1,205 answers are garbled, against 116 without, a rise of 7.8 percentage points (95% interval +4.3 to +11.6 over the problems). The pilot showed the same direction on fewer answers. Both conditions ran at the same time on the same server, so the excerpts are the likely cause, through their length or their content. The garbling rises on both kinds of question: from 36 to 73 of 615 answers on the calculations, and from 70 to 117 of 495 on the parts in words. On the calculations, Gemma's answers that stay coherent also score lower with the excerpts (26.5% against 29.5%), so its loss there is not only due to garbling.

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

- The split by kind of question (in words, calculations, drawings) was made after seeing the results per exam. It follows the answer types of the question database and was not tuned, but it was not planned either. Rerunning the same 241 parts cannot confirm it; other exams can, or a split fixed before the next comparison.
- The page reports 56 intervals (four models on all parts, on ten exams and on three kinds of question). About three of them would exclude zero by chance alone, so a single interval that only just excludes zero, such as DeepSeek's or Qwen's over all parts, is weak evidence on its own.
- On the parts in words, the grader compares the answer with a solution that often uses the course's own terms. Answers that borrow these terms from the excerpts may be graded higher partly for their wording. No sample of these grades has been checked by hand.
- The grader, DeepSeek, also grades its own answers.
- Tables, formulas and scans are lost when the documents are turned into text, so part of the material, such as the tables of the Baustatik II aid sheets, never reaches the models.
- The excerpts are introduced to the models as students' summaries, although many come from exercise sheets, lecture slides and aid sheets.

## Next steps

Checking by hand a sample of the answers in words that gained would show whether they are better answers or only closer in wording to the solution. For calculations, the search would need to find worked solutions rather than other exercises' statements, for example by handing over an exercise's solution together with its statement. The results can then be set beside those of the other harnesses on the same 241 parts.

## How the run went

Five answers affect the scores. One answer of Apertus with excerpts (Hydraulik 4.d, run 1) counts as 0: its first request ran out of time, and the reply handed over for the continuation contained the text `<image>`, which the server takes for an image that was not sent and therefore refuses. Four answers of DeepSeek to Stahlbeton never got a valid grade and are left out: three with excerpts (3.c of run 4, 4.a and 4.b of run 5) and one without (4.b of run 2).

[`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh) ran runs 1 to 3 from 27 November (commit `93bb3e1`) and runs 4 and 5 from 28 November (commit `7a3dacc`). Runs 1 to 3 alone gave changes of +1.1 to +2.8 points over all parts, with only Apertus's interval excluding zero (the version of this page in commit `25dacf1`); runs 4 and 5 moved the changes over all parts by about half a point at most and narrowed their intervals, while some changes per exam moved by several points. [`runs/2026-11-26_rag_pilot_compare.py`](../../runs/2026-11-26_rag_pilot_compare.py) computes the scores and intervals, [`runs/2026-11-27_rag_pilot_details.py`](../../runs/2026-11-27_rag_pilot_details.py) the costs, the garbled answers and the sources of the excerpts, [`runs/2026-11-28_rag_full_checks.py`](../../runs/2026-11-28_rag_full_checks.py) the three parts and Gemma's interval, and [`runs/2026-11-28_rag_full_figures.py`](../../runs/2026-11-28_rag_full_figures.py) draws the charts.
