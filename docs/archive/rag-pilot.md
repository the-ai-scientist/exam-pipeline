# RAG pilot: excerpts of course material on Baustatik I and II

> Archived on 10 December 2026: the report of the RAG pilot on Baustatik I and II, kept as it was written apart from the paths of its links. The [RAG page](../results/rag.md#the-pilot) summarises it next to the full run.

This page records a first test of the RAG harness part ([rag.md](../harnesses.md#retrieval-augmented-generation-rag)), which adds excerpts of a course's material to every request of a part. On 27 November 2026, the four models of [baseline v3](baseline-v3.md) answered the 35 parts of Baustatik I (autumn semester 2022) and Baustatik II (spring semester 2026) in two arms, three times each. In the first arm, a request cut off at the time limit is continued once (`bare+continue`). The second arm is the same harness with five excerpts of the course's material added to each part (`bare+continue+rag-summaries`). Both arms ran at the same time. These are the two exams of v3 whose course material we had collected by then. The problems are still unreviewed drafts, so the scores are preliminary.

**In short.** DeepSeek, Qwen and Gemma score 3 to 4 points higher with the excerpts. DeepSeek does so in each of the three runs, and Qwen and Gemma in two of them. With only six problems in the two exams, none of these differences can be told apart from chance. DeepSeek and Qwen, whose reasoning is recorded, refer to an excerpt by its number in the reasoning of about half of their answers. The excerpts make each request about 2,000 tokens longer: DeepSeek and Qwen take 17 and 37 seconds longer per answer, and Apertus 55% longer. Gemma's answers were garbled more often with the excerpts (29 against 17 of 105), which may still be chance (p = 0.07). Apertus scores about 6% either way, too little to show an effect. The full bench has 86 problems instead of 6, which makes the interval several times narrower, although an effect of 3 to 4 points may still be close to what it can show.

## Setup

**Models and limits** are those of v3 ([setup](baseline-v3.md#setup)). DeepSeek V4.1 Flash 1017 and Qwen 3.6 35B run on RCP with 590 seconds per request, and Gemma 4 31B and Apertus v1.5 70B on CSCS with 290 seconds. All models had 48,000 tokens and were shown the question's figures. Both arms continue a request cut off at the time limit once, in the mode `conclude` ([continuation](../harnesses.md#the-timeout-continuation)), so the excerpts are the only difference between them. DeepSeek V4.1 Flash 1017, shown the figures, grades every answer with the grader prompt of v2.

**The excerpts** were retrieved once, on 26 November, from 9 documents for Baustatik I and 15 for Baustatik II (`retrieval.py problemdb/data/baustatik-i problemdb/data/baustatik-ii --corpus ../rag-corpus --name rag-summaries` with the default settings; corpus fingerprint `f0840599d715`). Most documents are students' summaries from baugis. Baustatik II also has three aid sheets and a lecture from the course page, which supplied 5 of the 175 excerpts. Each part gets the 5 best passages, at most 2 from one file, and the introduction to the excerpts calls them all students' summaries. Before the run, the retrieval was checked by reading each part's excerpts, and the corpus was checked against the solutions of both exams ([rag.md](../harnesses.md#retrieval-augmented-generation-rag)).

**The run.** [`runs/2026-11-26_rag_pilot.sh`](../../runs/2026-11-26_rag_pilot.sh), started at 13:08 on 27 November, ran six streams at the same time: the RCP models, Gemma and Apertus, each with and without excerpts, so that both arms met the same server load. In the first pass, 19 answers failed (3 of Apertus with excerpts, and on RCP 7 without excerpts and 9 with). A second pass answered all of them, and the 840 answers were in by 16:09. The grading was done at 18:11, and a second grading pass graded 4 of the 7 answers that had no valid grade. Three answers of DeepSeek to Baustatik II (2.e of run 1 and 3.c of run 3 with excerpts, 2.e of run 3 without) got no valid grade after three attempts in either pass and are left out. The run used commit `5d9b25d`, which is the branch `rag` with the branch `sampling-settings` merged in (kept as `rag-pilot-run`). No sampling option was set, so the requests were the same as without that merge.

**The comparison.** [`runs/2026-11-26_rag_pilot_compare.py`](../../runs/2026-11-26_rag_pilot_compare.py) gives each model's share of the points over the parts and runs, and the difference between the arms with a 95% paired bootstrap interval over the problems. Each exam has only three problems, so the interval over both exams rests on six problems; the per-exam intervals rest on three and are left out. The differences in each run show how much the result varies from run to run. [`runs/2026-11-27_rag_pilot_details.py`](../../runs/2026-11-27_rag_pilot_details.py) gives the remaining numbers on this page.

## Score with and without excerpts

| Model | Without | With | Difference | 95% interval | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 80.9 | 84.0 | +3.1 | −1.6 to +9.4 | +3.5 | +2.6 | +3.0 |
| Qwen 3.6 35B | 52.6 | 56.8 | +4.2 | −0.9 to +8.5 | +7.6 | +8.4 | −3.4 |
| Gemma 4 31B | 28.2 | 32.4 | +4.1 | −5.0 to +13.7 | +6.6 | −1.1 | +6.8 |
| Apertus v1.5 70B | 6.1 | 6.4 | +0.3 | −1.0 to +1.9 | −1.1 | −0.3 | +2.1 |

| Model | Baustatik I, without | with | Baustatik II, without | with |
|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 66.9 | 73.6 | 87.5 | 89.0 |
| Qwen 3.6 35B | 43.9 | 42.8 | 56.7 | 63.3 |
| Gemma 4 31B | 20.6 | 20.3 | 31.8 | 37.9 |
| Apertus v1.5 70B | 3.9 | 3.1 | 7.2 | 7.9 |

- **DeepSeek** scores higher with the excerpts in all three runs, by 2.6 to 3.5 points. Most of the gain is on Baustatik I (+5, +10 and +5 in the three runs). On Baustatik II it already scores 87.5% without them.
- **Qwen** gains on Baustatik II in every run (+10.8, +5.0 and +4.2). On Baustatik I its runs differ by up to 36 points (+0.8, +15.8 and −20.0), so its result there cannot be read as an effect.
- **Gemma** gains on Baustatik II by 9.6, 0.4 and 8.5 points in the three runs, and its result also depends on how many of its answers were garbled (see [Gemma](#gemma)).
- **Apertus** answers too few parts correctly in either arm for a difference to show.

For DeepSeek, Qwen and Gemma, the excerpts raise the score of 10, 13 and 12 of the 35 parts by more than 5% of their points, averaged over the three runs, and lower it on 7, 6 and 8. The net gain therefore comes from many parts moving in both directions rather than from a few parts that the excerpts solve.

## What the excerpts cost

| Model | Prompt tokens, without | with | Seconds, without | with | First request cut off, without | with |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 1,332 | 3,370 | 321 | 338 | 14 | 12 |
| Qwen 3.6 35B | 1,477 | 3,605 | 327 | 364 | 13 | 13 |
| Gemma 4 31B | 1,156 | 3,123 | 51 | 54 | 12 | 16 |
| Apertus v1.5 70B | 3,744 | 6,090 | 40 | 62 | 13 | 26 |

<sub><i>Medians per answer of the prompt tokens (all requests of the answer, figures included, which each model encodes differently) and of the seconds; the number of the 105 answers whose first request was cut off at the time limit.</i></sub>

The excerpts add about 2,000 tokens to each request. DeepSeek and Qwen take 17 and 37 seconds longer per answer (5% and 11%). Apertus takes 55% longer, and its first request is cut off at 290 seconds twice as often; the continuation finishes most of these answers (7 stay cut off, against 3 without excerpts).

## Gemma

Gemma's answers were garbled more often with the excerpts: 29 of 105 against 17, by the detector of [`runs/2026-11-26_gemma_sampling.py`](../../runs/2026-11-26_gemma_sampling.py) (a repetition at the end, letters of other scripts, or broken tokens). Both arms ran at the same time on the same server, so the server's state is unlikely to explain the difference. It could still be chance (Fisher's exact test, p = 0.07), or the longer prompt could make Gemma degenerate more often. On its coherent answers alone, Gemma scores 30.1% without the excerpts and 39.8% with them. Which answers stay coherent differs between the arms, so this is only a hint that the excerpts help Gemma when it does not degenerate.

## Which documents the excerpts came from

| Document | Pages | Excerpts, Baustatik I | Excerpts, Baustatik II | Named in the answers |
|---|---|---|---|---|
| Baustatik 1 & 2 (both courses) | 18 | 23 | 39 | 72 |
| PDF-2 (both courses) | 5 | 8 | 14 | 32 |
| Zusammenfassung Baustatik I_MS | 5 | 9 | | 31 |
| Zfsg Baustatik II (FS21) | 5 | | 16 | 28 |
| Zusammenfassung Baustatik II_MS | 5 | | 8 | 15 |
| ZF BS1 | 5 | 11 | | 12 |
| Zfsg Baustatik II (FS22) | 5 | | 11 | 9 |
| Eight other summaries | 4 to 12 | 9 | 22 | 46 |
| Aid sheets and lecture of Baustatik II (4 files) | 2 to 86 | | 5 | 11 |
| Two summaries never retrieved | 1 and 16 | 0 | 0 | 0 |

<sub><i>Excerpts: how many of the 60 excerpts of Baustatik I (12 parts × 5) and the 115 of Baustatik II each document supplied. Named: how often an answer of the arm with excerpts names one of the document's excerpts by its number ("[2]", "excerpt 3") in its reasoning or its text, once per answer and excerpt.</i></sub>

The excerpts come from most of the corpus: 8 of the 9 documents of Baustatik I and 11 of the 15 of Baustatik II supplied at least one. One summary of 18 pages, which covers both courses, supplied about a third of them (62 of 175) and the first excerpt of 20 of the 35 parts. It has 64 passages, about three times as many as most summaries of five pages, which gives it more chances to match, and the cap of 2 excerpts per file keeps it from supplying more. Length alone does not decide, though: the lecture's 86 passages supplied a single excerpt.

The aid sheets of the course were rarely retrieved: 4 excerpts from the DSM tables and none from the sheets on the Verformungsmethode and the integration table. Much of these sheets is tables and formulas that PyMuPDF extracts poorly or not at all. Part 2.c of Baustatik II refers to Tabelle V, which is on the third page of the sheet on the Verformungsmethode, but that page comes out of the PDF as its title alone (214 characters), since the table itself is not text. Part 2.c got no excerpt from that sheet.

The introduction to the excerpts asks the models to use what helps and does not ask them to cite the excerpts. DeepSeek and Qwen, whose reasoning the answer files keep, refer to an excerpt by its number in the reasoning of 45 and 60 of their 105 answers with excerpts, and in 1 and 0 of those without. In their final answers, 0 and 2 of them do. Gemma and Apertus write no separate reasoning, and their answers name an excerpt by its number in 5 and 12 of 105. The documents named most often follow those retrieved most often, except Zusammenfassung Baustatik I_MS, which is named 31 times for 9 excerpts.

## Limits

- Six problems are too few for the intervals to separate an effect of 3 to 4 points from chance, and the runs of Qwen and Gemma vary by more than that.
- Some parts of Baustatik II refer to a table of an aid sheet that the question does not include. The corpus has the sheet, but the table is not text in the PDF, so no model saw it in either arm.
- The introduction calls every excerpt a student's summary, although 5 of the 175 came from the course's aid sheets and lecture.
- DeepSeek grades its own answers, as in v3.
- Students' summaries can contain errors.

## Next steps

The next step is the full bench. The course material of the other eight exams of v3 is being collected from baugis. Once the corpus covers all ten courses and has been checked against their solutions, continue+RAG will be compared with continue on the 241 parts, both at the same time, in three runs or more. In the question database these parts form 86 problems, against 6 here. In the comparison of the correct strategy with v3 on nearly the same parts ([correct-v3](correct-v3.md)), the intervals were 5 to 12 points wide, so an effect of 3 to 4 points may still be close to what the full bench can show. Before that run, two changes are worth considering: giving the models the aid sheets' tables as images or as text from OCR, and introducing the excerpts as course material rather than as students' summaries. Gemma's rate of garbled answers will be compared between the arms again.
