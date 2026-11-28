# RAG on the full bench: excerpts of course material on the ten exams of v3

This page records the comparison of the RAG harness part ([rag.md](../harnesses/rag.md)) with the same harness without it, on the bench of [baseline v3](benchmark-v3.md). On 27 and 28 November 2026, the four models of v3 answered the 241 parts of the ten civil engineering exams three times, in two arms that ran at the same time. In the first arm, a request cut off at the time limit is continued once (`bare+continue`). The second arm is the same harness with five excerpts of the course's material added to each part (`bare+continue+rag-courses`). The [pilot](rag-pilot.md) had made the same comparison on the two Baustatik exams. The problems are still unreviewed drafts, so the scores are preliminary.

**In short.** With the excerpts, all four models score higher over the ten exams, by 1.1 to 2.8 points, but only Apertus's interval excludes zero. The change differs with what a part asks for. On the 99 parts answered in words or by a choice, every model gains, by 5.5 points (DeepSeek) to 19.7 (Gemma), and none of the four intervals includes zero. Part of this gain comes from three parts whose solution, a definition from the lecture, is partly contained in documents of the corpus; without them the gains are 4.0 to 19.3 points and still exclude zero. On the 123 parts with a calculation, which carry three quarters of the points, DeepSeek, Qwen and Apertus change by 0.5 to 2.1 points, within chance, and Gemma loses 3.9. The split by answer type was chosen after the results per exam had been seen. The excerpts add about 1,600 to 2,100 tokens to each answer's prompt, Apertus's first request is cut off at the time limit almost twice as often with them, and Gemma's answers are garbled more often (130 against 73 of 723).

## Setup

**Models and limits** are those of v3 ([setup](benchmark-v3.md#setup)). DeepSeek V4.1 Flash 1017 and Qwen 3.6 35B run on RCP with 590 seconds per request, and Gemma 4 31B and Apertus v1.5 70B on CSCS with 290 seconds. All models had 48,000 tokens and were shown the question's figures. Both arms continue a request cut off at the time limit once, in the mode `conclude` ([continuation](../harnesses/continuation.md)), so the excerpts are the only difference between them. DeepSeek V4.1 Flash 1017, shown the figures, grades every answer with the grader prompt of v2.

**The excerpts** were retrieved once, on 27 November, from the corpus of the ten courses, which holds 230 documents ([rag.md](../harnesses/rag.md#the-corpus)). Judging by their file names, roughly 130 are students' summaries and similar notes, 86 are exercise sheets or their solutions, and 16 are lectures, lecture slides or aid sheets. All come from baugis except the aid sheets and a lecture of Baustatik II, which come from the course page. Each part gets the 5 best passages of its own course's material, at most 2 from one downloaded file. Before the run, the corpus was checked against the questions and solutions of the ten exams, and past exams were left out. Eight documents that share part of the solution of one or two parts were kept, because that solution is a definition from the lecture (see [below](#parts-whose-solution-is-partly-in-the-corpus)). The run copied the excerpts into its results folder (file hash `14adef6c8989`), so that a later retrieval cannot change them.

**The run.** [`runs/2026-11-27_rag_full.sh`](../../runs/2026-11-27_rag_full.sh), started at 20:32 on 27 November with commit `93bb3e1`, ran six streams at the same time, as in the pilot: the RCP models, Gemma and Apertus, each with and without excerpts, so that both arms met the same server load. Gemma's and Apertus's streams were done by 04:45 and the RCP streams by 12:48 on 28 November. In the first pass, 2 answers of Apertus failed without excerpts and 3 with them, and on RCP 37 without and 39 with, most of them because the server ended the reply. The later passes answered all of them except one of Apertus with excerpts (Hydraulik 4.d, run 1): its first request was cut off, and its continuation failed in every pass because the reply it hands over contains the text `<image>`, which the CSCS server reads as a placeholder for an image. That answer counts as 0. [`runs/2026-11-27_rag_full_early_grade.sh`](../../runs/2026-11-27_rag_full_early_grade.sh) graded Gemma's and Apertus's answers while the RCP models were still answering. Once the main grading had started, the two shared the RCP key's limit of 15 requests per minute and slowed each other down, so the run was restarted at 16:12 with more grading requests at a time (commit `0168949`), which does not change the grades. The grading was done at 21:20, and a second start graded 5 of the 7 answers that still had no valid grade. Two answers of DeepSeek to Stahlbeton (4.a of run 1 with excerpts, 4.b of run 2 without) got no valid grade and are left out.

**The comparison.** [`runs/2026-11-26_rag_pilot_compare.py`](../../runs/2026-11-26_rag_pilot_compare.py) gives each model's share of the points over the parts and runs, and the difference between the arms with a 95% paired bootstrap interval over the problems. The interval shows how much the difference depends on which problems are in the bench, not the variation between runs, which the differences of each run show instead. The 241 parts form 86 problems, but seven of the ten exams have only 3 to 5, so the intervals per exam rest on few problems. The split by answer type uses the answer types that the question database gives each part. The parts this page calls calculations are those whose answer types include a derivation, that is, a result to be worked out numerically or symbolically. [`runs/2026-11-27_rag_pilot_details.py`](../../runs/2026-11-27_rag_pilot_details.py) gives the costs, Gemma's garbled answers and the documents used, [`runs/2026-11-28_rag_full_checks.py`](../../runs/2026-11-28_rag_full_checks.py) the checks asked for by a review of this page, and [`runs/2026-11-28_rag_full_figures.py`](../../runs/2026-11-28_rag_full_figures.py) draws the charts.

## Score with and without excerpts

| Model | Without | With | Difference | 95% interval | Run 1 | Run 2 | Run 3 |
|---|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 83.6 | 86.0 | +2.4 | −1.1 to +5.8 | +4.2 | +1.3 | +1.7 |
| Qwen 3.6 35B | 66.3 | 69.1 | +2.7 | −0.4 to +5.9 | +0.1 | +5.2 | +2.9 |
| Gemma 4 31B | 27.9 | 29.1 | +1.1 | −2.5 to +5.9 | −0.4 | −0.4 | +4.2 |
| Apertus v1.5 70B | 18.1 | 20.9 | +2.8 | +0.3 to +5.8 | +3.0 | +1.4 | +4.1 |

<sub><i>Score in % of the points of the 241 parts over the three runs, and the difference between the arms in each run alone.</i></sub>

DeepSeek, Qwen and Apertus score higher with the excerpts in each of the three runs, Qwen by only 0.1 point in the first. Gemma gains in one run and loses slightly in the other two. The net gain is the balance of many parts moving in both directions: for DeepSeek, Qwen, Gemma and Apertus, the excerpts raise the score of 56, 63, 80 and 81 of the 241 parts by more than 5% of their points, averaged over the runs, and lower it on 33, 54, 64 and 50.

## By answer type

![Change in score with the excerpts per model, on all parts, on the parts answered in words or by a choice, and on the parts with a calculation](figures/rag-full/rag_by_type.png)

The chart shows each model's change in score with the excerpts on all parts, on the parts answered in words or by a choice, and on the parts with a calculation; the 19 parts that ask for a drawing are only in the table below. On the parts answered in words or by a choice, every model scores higher with the excerpts and no interval includes zero. On the parts with a calculation, the intervals of DeepSeek, Qwen and Apertus include zero but reach up to about +5.5 points, so they neither show a gain nor rule out a small one, and Gemma loses. Since the parts with a calculation carry 624 of the 832 points, the change over all parts stays small.

| Answer type | Parts | Problems | Points | DeepSeek | Qwen | Gemma | Apertus |
|---|---|---|---|---|---|---|---|
| Explanation or choice | 99 | 61 | 154 | +5.5 (+0.4 to +10.5) | +6.1 (+1.2 to +11.4) | +19.7 (+10.1 to +30.2) | +13.5 (+5.3 to +22.7) |
| Calculation | 123 | 34 | 624 | +1.3 (−2.8 to +5.5) | +2.1 (−1.5 to +5.6) | −3.9 (−7.2 to −0.8) | +0.5 (−1.6 to +2.8) |
| Drawing | 19 | 16 | 54 | +6.0 (−0.4 to +10.4) | +0.6 (−11.4 to +12.9) | +6.4 (−10.7 to +32.5) | −1.5 (−8.0 to +7.4) |

<sub><i>Difference with − without and its 95% interval, in points of 100. Calculation: the parts whose answer types include a derivation; explanation or choice: the parts whose only answer types are an explanation or a choice; drawing: the other parts, which all ask for a drawing. Problems: those with at least one part of the type, so a problem can count in two rows.</i></sub>

On the parts answered in words or by a choice, DeepSeek rises from 87.7% to 93.2%, Qwen from 77.2% to 83.3%, Gemma from 27.1% to 46.8% and Apertus from 51.9% to 65.4%. As a share of the points each model was missing without the excerpts, the gains are closer than the differences suggest: Qwen, Gemma and Apertus recover 27% to 28% of them and DeepSeek 45%.

## By exam

![Change in score with the excerpts per exam and model](figures/rag-full/rag_by_exam.png)

The chart gives the change for each exam and model, in bold where its interval excludes zero. The three exams at the top, Verkehrsplanung, Hydrology and Geologie, are the three with the largest share of parts answered in words or by a choice (58% to 88%), and every model scores higher on them with the excerpts. Baustatik I and II, Stahlbeton and Hydraulik, whose parts are mostly calculations, change little or lose. Grundbau, also mostly calculations, is the exception: DeepSeek and Qwen gain 5.9 and 7.4 points there, both intervals excluding zero, while Apertus loses 4.3. With 4 problems, this may well be chance. Most cells rest on 3 to 5 problems and should be read together rather than one by one.

The pilot had found DeepSeek, Qwen and Gemma 3 to 4 points higher with the excerpts on the two Baustatik exams. That gain did not recur: on Baustatik I and II the changes now lie between −2.5 and +3.6 points, except Gemma's −9.5 on Baustatik II. The pilot's excerpts were not the same, since the corpus and the cap per file changed between the two runs, and its six problems were too few to show an effect of that size.

## Parts whose solution is partly in the corpus

When the corpus was built, eight documents were found to share part of the solution of three parts: seven with Verkehrsplanung 5.d (one also with 4.a) and one with Wasserbau 1.13. These solutions are definitions from the lecture, so the documents were kept. The excerpts of these three parts include 1 or 2 passages from those documents, and all four models score much higher on them with the excerpts: DeepSeek from 41.7% to 77.8%, Qwen from 19.4% to 75.0%, Gemma from 5.6% to 52.8% and Apertus from 11.1% to 72.2%.

Without these three parts, the gain on the parts answered in words or by a choice becomes +4.0 points for DeepSeek (+0.3 to +7.2), +4.8 for Qwen (+1.0 to +8.0), +19.3 for Gemma (+10.1 to +29.6) and +12.1 for Apertus (+5.0 to +20.1), so it holds for all four models but is smaller for DeepSeek and Qwen. On Verkehrsplanung without its two parts, the gains become +4.8 for DeepSeek (−1.1 to +10.9), +10.4 for Qwen (+1.3 to +20.8), +12.5 for Gemma (−0.3 to +24.1) and +13.1 for Apertus (+6.0 to +24.1). The large gains on these three parts show what the excerpts can do when they contain the answer that a part asks for.

## What the excerpts cost

| Model | Prompt tokens, without | with | Seconds, without | with | First request cut off, without | with | Still cut off, without | with |
|---|---|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 990 | 2,611 | 110 | 94 | 76 | 67 | 3 | 0 |
| Qwen 3.6 35B | 1,092 | 2,777 | 85 | 79 | 7 | 7 | 3 | 2 |
| Gemma 4 31B | 859 | 2,633 | 20 | 20 | 78 | 98 | 35 | 60 |
| Apertus v1.5 70B | 1,907 | 4,001 | 18 | 28 | 61 | 113 | 20 | 29 |

<sub><i>Medians per answer of the prompt tokens (all requests of the answer, figures included, which each model encodes differently) and of the seconds; the number of the 723 answers (722 for Apertus with excerpts) whose first request was cut off at the time limit, and of those still cut off after the continuation.</i></sub>

The excerpts add 1,600 to 2,100 tokens to each answer's prompt. DeepSeek and Qwen took a little less time per answer with them, a median of 94 instead of 110 seconds and 79 instead of 85, although DeepSeek wrote about 250 more tokens per answer. In the pilot both were slower with the excerpts, so these small differences in time are not a stable effect. Apertus takes 10 seconds longer, and its first request is cut off at 290 seconds nearly twice as often, mostly on parts with a calculation (106 of their 368 answers against 60 of 369); the continuation finishes most of these. Gemma's first request is also cut off more often, and more of its answers stay cut off after the continuation (60 against 35).

## Gemma

Gemma's answers were garbled more often with the excerpts: 130 of 723 against 73, by the detector of [`runs/2026-11-26_gemma_sampling.py`](../../runs/2026-11-26_gemma_sampling.py) (a repetition at the end, letters of other scripts, or broken tokens). That is 7.9 points of 100 more, with a 95% interval of +3.1 to +12.8 from a bootstrap over the 86 problems, which keeps the three runs of a part together. In the pilot, the difference went the same way (29 against 17 of 105) but could still have been chance. Both arms ran at the same time on the same server, so the excerpts are the likely cause, through their length or their content. The garbling rises on both kinds of parts: from 24 to 48 of 369 answers on the parts with a calculation, and from 45 to 71 of 297 on those answered in words or by a choice. On the parts with a calculation, Gemma's coherent answers also score lower with the excerpts (26.2% against 29.8%), and on the parts answered in words or by a choice they score 55.2% with the excerpts and 30.6% without. Which answers stay coherent differs between the arms, so these two scores compare different sets of answers.

## Which documents the excerpts came from

| Course | Parts | Documents used | Download with the most excerpts | Its share |
|---|---|---|---|---|
| Baustatik I | 12 | 7 of 9 | Baustatik 1 & 2 (a summary of both courses) | 37% |
| Baustatik II | 23 | 11 of 16 | Baustatik 1 & 2 | 32% |
| Geodätische Messtechnik | 11 | 9 of 10 | PDF-4 | 33% |
| Geologie und Petrographie | 34 | 9 of 10 | Zusammenfassung 2015 HS (two summaries) | 32% |
| Grundbau | 24 | 11 of 11 | ML (model solutions of the exercises) | 34% |
| Hydraulik | 27 | 23 of 37 | 2012 HS Übungen mit Musterlösungen, and the exercise series (each) | 40% |
| Hydrology | 38 | 13 of 20 | Hydrology Summary HS20 | 24% |
| Stahlbeton I und II | 16 | 25 of 59 | Serien mit ML 2023 (exercise series with solutions) | 40% |
| Verkehrsplanung | 31 | 31 of 37 | 2014-verkehrsplanung (lecture slides and exercises of 2014) | 32% |
| Wasserbau | 25 | 20 of 24 | ZF Wasserbau_MS | 21% |

<sub><i>Documents used: those that supplied at least one excerpt, of the course's documents in the corpus (some summaries cover both Baustatik courses). Share: of the course's excerpts (5 per part); the cap of 2 per part and download limits it to 40%.</i></sub>

157 of the 230 documents supplied at least one of the 1,205 excerpts. Exercise sheets are worded like exam questions, so they rank high in both searches. In Hydraulik, a collection of old exercises with their solutions and the course's exercise series each supply 2 of every part's 5 excerpts, and in Stahlbeton the zip of exercise series supplies 2 of every part's 5. Almost all of these are the exercises' statements rather than their solutions: 101 of Hydraulik's 135 excerpts and 31 of Stahlbeton's 80 are statements of other exercises. Both exams changed little with the excerpts. In Grundbau, where DeepSeek and Qwen gained, a third of the excerpts came from a collection of model solutions of the course's exercises.

DeepSeek and Qwen, whose reasoning the answer files keep, refer to an excerpt by its number in the reasoning of 263 and 565 of their 723 answers with excerpts, against 14 and 18 without, where the pattern matches something else. In the text of the answer, Qwen, Gemma and Apertus name an excerpt in 62, 63 and 159 answers with excerpts, against 2 to 6 without. The models thus refer to the excerpts in the reasoning of many answers, Qwen in most of them, but rarely cite them in the answer they hand in.

## Limits

- The split by answer type was chosen after the results per exam had been seen. It follows the answer types of the question database and was not tuned, but it is one of several splits that could have been tried. Another run on the same 241 parts cannot confirm it, since the interval resamples the same problems; that needs other exams, or the split fixed before the next comparison.
- The page reports 56 intervals (four models on all parts, ten exams and three answer types). At 95%, about three of them would exclude zero by chance alone, so a single interval close to zero, such as Apertus's +0.3 to +5.8 over all parts or Gemma's −3.9 on the parts with a calculation, is weak evidence on its own.
- The score weighs each part by its points, so the exams and parts with many points, mostly calculations, decide the change over all parts.
- On the parts answered in words, the grader compares the answer with a solution that often uses the course's own terms. Answers that take these terms from the excerpts may be graded higher partly for their wording, and no sample of these grades has been checked by hand.
- Three parts gain mostly because documents of the corpus contain part of their solution, a definition from the lecture.
- DeepSeek grades its own answers, as in v3.
- The introduction calls every excerpt a student's summary, although many come from exercise sheets, lecture slides and aid sheets.
- Tables, formulas and scans extract poorly or not at all, so part of the material is missing from the corpus, such as Tabelle V of the Baustatik II aid sheet, to which part 2.c refers.
- One answer of Apertus with excerpts counts as 0 because of the `<image>` failure of the continuation.

## Next steps

A check by hand of a sample of the answers in words that gained with the excerpts would show whether they are better answers or only closer in wording to the solution. The continuation hands the model's reply over as text, so a reply that contains `<image>` makes the CSCS server refuse the request; escaping that text would fix it for every harness with the continuation. The continue+RAG results can then be set beside those of the other harnesses on the same 241 parts.
