# The correct strategy on v3: a proposer and a corrector, with concise

> Archived on 10 December 2026: the first measurement of the corrector, kept as it was written apart from the paths of its links. The [corrector page](../results/corrector.md#the-first-run-in-november) summarises it next to the later comparison with the continuation.

This page measures the first multi-agent harness, the correct strategy ([correct.md](../harnesses.md#the-corrector), version 2), against [baseline v3](baseline-v3.md), one request with the concise modifier. A proposer writes an answer, then a corrector, with the question, its figures and the proposal, checks it and writes the answer handed in. The four models of v3 answered every part of the ten exams twice this way on 24 November 2026, and the answers were graded as in v3. The problems are still unreviewed drafts, so the scores are preliminary.

**In short.** Correct scores higher than concise for every model, but only DeepSeek's gain (+9.7 points) is clearly more than noise, and most of it comes from a faster server rather than from the corrector: the proposals of DeepSeek were left empty less often than the concise answers of v3, at the same prompt. On the answers where both the proposal and the concise answer finished cleanly, the corrector adds about 3 points for DeepSeek and less than 1 for Qwen and Apertus. Gemma's comparison is not usable: its server wrote garbled text during much of run 1, in the proposals as well, which have the same prompt as concise. Correct takes about twice the time per answer.

## Setup

Everything is as in v3 ([setup](baseline-v3.md#setup)): the 241 parts of the ten civil engineering exams, the four models shown the question's figures, 48,000 tokens or 590 seconds per agent (290 seconds for Gemma and Apertus), and DeepSeek V4.1 Flash 1017 shown the figures as grader, with the grader prompt of v2.

**The strategy.** The proposer gets the same messages as a concise answer of v3. The corrector gets the question and its figures again, the proposal with its reasoning left out, and a request to check it as an examiner would (every given value, step, number and unit, recomputing the key results) and to write the complete answer it would hand in. Each agent has its own full budget. In version 2 the proposal is handed in instead of the correction when the corrector's budget is spent, when its reply is empty, cut off at the time limit or degenerates into repeating itself; a proposal that was cut off or degenerated reaches the corrector trimmed and marked as such.

**The run.** [`runs/2026-11-24_v3_correct.sh`](../../runs/2026-11-24_v3_correct.sh), started at 16:53 on 24 November: three solve passes per server, the answers all in by 01:24, the grading done at 04:18. 32 requests failed (a short loss of the Mac's network connection in the evening, which hit both servers at once, RCP ending streams in the middle of the reasoning, and Gemma's replies stopped by CSCS just before 290 seconds), and every one was answered in a later pass. Of the 1,928 answers, 1,924 were graded; four answers of Qwen to Baustatik II (2.g twice, 2.h and 3.c) got no valid grade after three attempts, in two grading passes, and are left out.

**The comparison.** Each model is compared with its two concise runs of v3 on the 235 parts graded in all sixteen runs ([script](../../runs/2026-11-25_correct_vs_concise.py)). The difference is the mean of correct's two runs minus the mean of concise's, with a 95% paired bootstrap interval over the problems, which shows how much the difference depends on which problems are in the benchmark, not the variation between runs; the two runs of each harness show that.

## Correct against concise

![Score with the correct strategy and with one request](figures/correct-v3/correct_vs_concise.png)

| Model | Concise, run 1 | run 2 | Correct, run 1 | run 2 | Correct − concise | 95% interval |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 63.1 | 67.3 | 72.8 | 77.0 | +9.7 | +5.7 to +13.7 |
| Qwen 3.6 35B | 66.9 | 65.4 | 67.1 | 68.2 | +1.5 | −1.3 to +3.8 |
| Gemma 4 31B | 23.1 | 17.8 | 19.3 | 28.3 | +3.4 | −3.1 to +8.6 |
| Apertus v1.5 70B | 18.4 | 18.9 | 19.2 | 19.4 | +0.7 | −1.7 to +3.3 |

- **DeepSeek** scores more in both runs of correct than in both runs of concise, by 5 to 14 points.
- **Qwen** and **Apertus** are a little higher with correct, by less than the problems' interval allows to call a gain.
- **Gemma** moves by 9 points between its two runs of correct, more than the difference to concise (see [Gemma](#gemma-a-broken-server-in-run-1)).

![Change in score per exam with the correct strategy](figures/correct-v3/correct_by_exam.png)

Per exam, DeepSeek gains most on the exams where it ran out of time in v3: +27 on Grundbau, +15 on Baustatik I, +12 on Baustatik II. Gemma's −40 and −42 on Geologie und Petrographie and Hydrology come from run 1 alone, when its server was broken.

## Where DeepSeek's gain comes from

The proposer of correct gets exactly the messages of a concise answer, so if the server were as fast as during v3, its proposals would be as often empty as the concise answers. They were not: 57 of DeepSeek's 482 proposals were cut off before anything was written, against 76 of its concise answers in v3. RCP was faster that night: DeepSeek wrote 49 and 58 tokens per second in its finished proposals, against 42 and 50 in v3's concise answers.

Splitting DeepSeek's 170 extra points (over both runs, on every part graded with both harnesses) by what happened to each answer:

| DeepSeek's answers | Answers | Concise | Correct | Points gained |
|---|---|---|---|---|
| Concise answer empty, proposal written, correction handed in | 30 | 0% | 88% | +121.5 |
| Concise answer empty, proposal written and handed in (correction unusable) | 4 | 0% | 41% | +14.5 |
| Both empty; the corrector answered from scratch | 42 | 0% | 6% | +13.5 |
| Concise answer written, proposal empty | 14 | 84% | 63% | −12 |
| Both written, correction handed in | 383 | 85% | 88% | +33.3 |
| Both written, proposal handed in (correction unusable) | 6 | 94% | 93% | −0.5 |

About four fifths of the gain (136 points) are answers that concise left empty and the proposer finished: a matter of server speed and of the time limit, not of the corrector. When the proposal is empty, the corrector, which then answers the question alone with its own budget, rarely finishes either (6%).

**The corrector itself.** Taking only the answers where both the concise answer and the proposal finished by themselves, without repetition, isolates what the corrector adds:

| Model | Answers | Concise | Correct | Difference | 95% interval |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 386 | 85.7 | 88.6 | +2.8 | +0.9 to +4.8 |
| Qwen 3.6 35B | 462 | 68.5 | 69.3 | +0.7 | −1.2 to +2.9 |
| Gemma 4 31B | 368 | 20.7 | 26.6 | +5.9 | −1.2 to +11.4 |
| Apertus v1.5 70B | 373 | 23.8 | 24.6 | +0.8 | −2.3 to +3.9 |

The selection depends on the answers, so these intervals are only a guide. The corrector helps DeepSeek a little, and for Qwen and Apertus it makes no difference that two runs can show. Gemma's +5.9 includes proposals that were garbled without repeating (next section), which this filter does not catch.

## Gemma: a broken server in run 1

During much of run 1, Gemma's replies were often garbled: they start with fragments such as `Hearthstone. Describe the CONTENTS OF THE IMAGE…` or `. Use the correct same units consistent with the same units asHSP}` and go on in mixed languages. Since the proposer has concise's prompt, this is the server, not the strategy: in run 1, 32 proposals degenerate into repetition and 48 are cut off at the time limit, against 15 and 23 of the concise answers of v3, and the median proposal takes 41 seconds against 13. In run 2 the proposals are close to v3 again (15 repeating, 26 cut off, 23 seconds).

| Gemma | Hydrology, run 1 | run 2 | Geologie, run 1 | run 2 | Proposal handed in, run 1 | run 2 |
|---|---|---|---|---|---|---|
| Concise (v3) | 89.5% | 74.6% | 69.0% | 51.7% | | |
| Correct | 14.9% | 65.3% | 28.7% | 11.5% | 110 | 59 |

The corrector also degenerates often: 110 of Gemma's 241 answers of run 1 and 59 of run 2 fell back on the proposal because the correction was cut off or repeated itself. Gemma's run-1 score of correct, and therefore its difference to concise, says more about the server that evening than about the strategy. Its run-2 score, 28.3%, is above both concise runs.

## Cost

| Model | Median seconds per answer, concise | Correct | Median answer characters, concise | Correct |
|---|---|---|---|---|
| DeepSeek | 135 / 98 | 233 / 197 | 777 / 816 | 942 / 1,030 |
| Qwen | 87 / 95 | 167 / 178 | 1,883 / 1,943 | 2,172 / 2,164 |
| Gemma | 13 / 13 | 295 / 87 | 2,490 / 2,560 | 3,537 / 2,625 |
| Apertus | 9 / 11 | 33 / 26 | 2,006 / 2,172 | 2,247 / 2,426 |

Correct makes two requests per answer and takes about twice as long. The two runs took 8.5 hours of solving and 3 hours of grading. Apertus's answers were cut off at the time limit far less often (9 and 16 against 30 and 42), because the corrector usually rewrites a cut-off proposal in full, but its score did not change.

## The scores with correct

The charts of v3, for the correct runs: answers, score without figures, points, parts with figures, kinds of answer and exams.

![Answers asked, written and graded per model](figures/correct-v3/coverage.png)

![Score of each model on the parts without figures](figures/correct-v3/overall.png)

![Points earned and lost by each model](figures/correct-v3/points.png)

![Score of each model on parts without and with figures](figures/correct-v3/figures.png)

![Score of each model per kind of answer](figures/correct-v3/types.png)

![Score of each model per exam](figures/correct-v3/by_exam.png)

Over all 241 parts, DeepSeek earns 75% of the points with correct, Qwen 67%, Gemma 24% and Apertus 19%. DeepSeek still loses 13% of its points to answers cut off before anything was written (25% in v3). On the 90 parts without figures DeepSeek scores 93% and Qwen 85%; Gemma's 34% there (62% in v3) is the broken run 1 on Hydrology and Geologie, two exams without figures.

## What this means for the next steps

- **The corrector is not worth its cost on these models as it stands.** It doubles the time per answer and adds about 3 points for DeepSeek, nothing measurable for Qwen and Apertus.
- **DeepSeek's main loss is still the time limit.** Answers that are cut off empty decide its score more than any correction: the continuation tool (harness 1, `docs/harness-1.md` on the `continuation` branch), which lets a cut-off answer finish in a second request, addresses that directly.
- **The server's state shifts the scores as much as the harnesses do.** A harness should be compared with its baseline in the same night, interleaved, rather than with a baseline run on another day.
- **Gemma's run 1 should be run again** before anything is concluded about Gemma with correct.

## Limits

- **Drafts.** The problems are not reviewed yet.
- **Different nights.** Concise ran on 23 November, correct on 24 November, with different server speeds; the comparison of the [corrector alone](#where-deepseeks-gain-comes-from) only partly corrects for this.
- **Two runs.** Each harness has two runs, and Gemma's vary by up to 9 points.
- **The grader** grades DeepSeek's own answers, and was not checked against reference grades in its 1017 version.
- **Left out.** Four answers of Qwen without a valid grade; the six parts with a missing grade in any of the sixteen runs are left out of the comparison.

## How to reproduce

The answers and grades come from [`runs/2026-11-24_v3_correct.sh`](../../runs/2026-11-24_v3_correct.sh). [`runs/rebuild_figures_v3.sh`](../../runs/rebuild_figures_v3.sh) rebuilds the report, the charts and the comparison by [`runs/2026-11-25_correct_vs_concise.py`](../../runs/2026-11-25_correct_vs_concise.py), and copies the charts into `docs/results/figures/correct-v3/`. The two tables on the corrector alone and on Gemma's exams were computed from the same answer and grade files, not by a script in the repository.
