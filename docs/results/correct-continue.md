# The correct strategy with the continuation, against one request with the continuation

This page measures the correct strategy (a proposer, then a corrector; [correct.md](../harnesses/strategies/correct.md), version 3) against the bare strategy, one request, both with the continuation ([continuation.md](../harnesses/continuation.md)): a request cut off at the time limit is continued once, with its reasoning handed over and thinking switched off. The four models of v3 answered the 241 parts of the ten civil engineering exams three times in both arms, and **both arms ran at the same time**, so that the server's speed, which decided most of the earlier comparison ([correct-v3](correct-v3.md)), is the same for both. The problems are still unreviewed drafts, so the scores are preliminary.

**In short.** With the continuation, almost every answer of DeepSeek and Qwen finishes, so the difference between the arms is what the corrector adds. It adds **3.0 points for DeepSeek** (85.9% against 82.9%, interval +0.9 to +5.2), higher in all three runs; **1.2 for Apertus**, small but in all three runs; and **1.5 for Qwen**, which cannot be told from noise: two runs up by 2–3 points, one down by 1.4. **Gemma loses 3.0 points**, within noise, because its server garbles whole exams at a time in both arms. Correct takes about twice the time per answer for DeepSeek and Qwen and three to four times for Gemma and Apertus.

## Setup

As in v3 ([setup](benchmark-v3.md#setup)): the 241 parts (832.5 points) of the ten exams, physics left out; DeepSeek V4.1 Flash 1017, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B, shown the question's figures; 48,000 tokens; 590 seconds per request on RCP (DeepSeek, Qwen) and 290 on CSCS (Gemma, Apertus); DeepSeek V4.1 Flash 1017 shown the figures as grader. No concise modifier: the continuation takes its place, and bare+continue is also the baseline of the RAG run (`docs/results/rag-full.md` on the `rag` branch).

**The arms.** `bare+continue`: one request, continued once if cut off at the time limit. `correct+continue`: the proposer gets the same messages as a bare answer; the corrector gets the question, its figures and the proposal, checks it and writes the answer handed in; each agent has its own full budget and its own continuation. In version 3, the proposal is handed in instead of the correction when the corrector's reply is unusable (empty, cut off or repeating), unless the proposal has no text and the correction has some.

**The runs.** [`runs/2026-12-08_correct_continue.sh`](../../runs/2026-12-08_correct_continue.sh), one run per launch, six streams at once (bare and correct for each server), 12 requests a minute in all:

| Run | Started | Answers in | Graded | Notes |
|---|---|---|---|---|
| 1 | 8 Dec, 00:16 | 05:46 | 08:46 | one grade retried later |
| 2 | 8 Dec, 09:10 | 15:53 | 19:05 | daytime: RCP returned dozens of server errors and cut many streams mid-reasoning, and the Mac slept twice (26 minutes); 26 answers retried in a second launch and 2 more on 9 Dec |
| 3 | 9 Dec, 00:19 | 05:31 | 08:37 | one grade retried in a second launch |

At the end, all 5,784 answers (4 models × 2 arms × 3 runs × 241 parts) are answered and graded. Five answers are empty: three of DeepSeek's (two in bare, one in correct) reasoned through all 48,000 tokens without writing an answer, and two of Gemma's stopped without writing anything; they count as 0, as in every run.

**The comparison** ([script](../../runs/2026-12-09_correct_continue.py)): on all 241 parts, the mean of correct's three runs minus the mean of bare's, with a 95% paired bootstrap interval over the 86 problems. The interval shows how much the difference depends on which problems are in the benchmark, not the variation between runs; the three runs show that.

## Correct against bare

![Score with the correct strategy and with one request, both with the continuation](figures/correct-continue/correct_vs_bare.png)

| Model | Bare, runs 1 / 2 / 3 | Correct, runs 1 / 2 / 3 | Correct − bare per run | Mean, bare → correct | Correct − bare | 95% interval |
|---|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 82.3 / 83.6 / 82.9 | 85.4 / 85.2 / 87.1 | +3.1 / +1.6 / +4.2 | 82.9 → 85.9 | **+3.0** | +0.9 to +5.2 |
| Qwen 3.6 35B | 65.6 / 64.8 / 68.9 | 68.0 / 68.2 / 67.4 | +2.4 / +3.4 / −1.4 | 66.4 → 67.9 | +1.5 | −0.9 to +4.0 |
| Gemma 4 31B | 27.2 / 35.5 / 30.6 | 20.5 / 34.7 / 29.2 | −6.6 / −0.8 / −1.4 | 31.1 → 28.1 | −3.0 | −8.0 to +2.1 |
| Apertus v1.5 70B | 17.4 / 18.4 / 19.3 | 19.7 / 18.8 / 20.2 | +2.3 / +0.4 / +0.8 | 18.4 → 19.5 | +1.2 | +0.1 to +2.4 |

- **DeepSeek** scores more with correct in every run, by 1.6 to 4.2 points, and its interval excludes zero.
- **Apertus** gains about a point in every run; its interval only just excludes zero.
- **Qwen** looked like a 3-point gain after two runs, but run 3 went the other way: its bare run 3 was its best (68.9), its correct runs barely moved (67.4 to 68.2).
- **Gemma**'s runs vary by 8 points within each arm, more than the difference between the arms ([below](#gemma-a-server-that-garbles-whole-exams)).

![Change in score per exam with the correct strategy](figures/correct-continue/correct_by_exam.png)

Per exam, DeepSeek gains most on Baustatik II (+10), Geodätische Messtechnik (+6) and Baustatik I (+5), and loses only on Verkehrsplanung (−3), where Qwen loses too (−4). Gemma's column, from +28 on Hydrology to −15 on Wasserbau, is the server, not the strategy.

## What the corrector adds

In [correct-v3](correct-v3.md), without the continuation, four fifths of DeepSeek's gain came from proposals that finished where the concise answer, on another night, had been cut off empty. Here, the continuation finishes those answers in both arms, and the two arms ran together, so almost the whole difference is the corrector. Taking only the answers where both the bare answer and the proposal finished by themselves, without being cut off or repeating:

| Model | Answers (of 723) | Bare | Correct | Difference | 95% interval |
|---|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 719 | 83.6 | 86.5 | +2.9 | +0.8 to +5.0 |
| Qwen 3.6 35B | 723 | 66.4 | 67.9 | +1.5 | −0.8 to +4.0 |
| Gemma 4 31B | 638 | 32.5 | 27.9 | −4.6 | −10.0 to +0.6 |
| Apertus v1.5 70B | 707 | 18.7 | 19.8 | +1.1 | 0.0 to +2.3 |

For DeepSeek, Qwen and Apertus this is nearly the whole comparison, and DeepSeek's +2.9 matches the +2.8 measured for the corrector alone in correct-v3. The selection depends on the answers, so these intervals are only a guide.

**How the answers ended** (per run, from `correct_answers.csv`):

| Model | Bare: continued | Correct: continued | Proposal handed in | Corrector cut off | Corrector repeating |
|---|---|---|---|---|---|
| DeepSeek | 11 / 25 / 13 | 15 / 38 / 16 | 4 / 0 / 1 | 0 / 0 / 0 | 0 / 0 / 0 |
| Qwen | 4 / 8 / 4 | 1 / 14 / 12 | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Gemma | 28 / 25 / 18 | 72 / 81 / 53 | 35 / 44 / 19 | 27 / 40 / 15 | 32 / 31 / 15 |
| Apertus | 12 / 15 / 8 | 14 / 33 / 17 | 0 / 8 / 1 | 0 / 8 / 1 | 0 / 0 / 0 |

"Continued" counts answers in which at least one request was cut off at the time limit and continued. More continuations in run 2 for every model: it ran in the day, on slower servers. DeepSeek's and Qwen's correctors are never cut off for good and never repeat, so the fallback to the proposal almost never happens. Gemma's corrector is cut off or repeats in 12% to 29% of the answers, depending on the run, and the proposal is then handed in instead.

## Gemma: a server that garbles whole exams

Gemma's replies are often garbled in both arms: they start with or drift into fragments such as `ownload ownload ownload`, stray Chinese characters or HTML entities, as in v3 and correct-v3. The parts are answered roughly exam by exam, so a period when the server garbles hits most of one exam in one arm and run. On Hydrology, Gemma's bare runs score 1.6%, 5.6% and 50.0%, its correct runs 47.6%, 18.1% and 74.2%; in v3 it scored 89.5% and 74.6% there with concise. On Wasserbau the dip falls on correct instead (36 / 44 / 48 bare against 14 / 46 / 21 correct). Gemma's per-exam changes and its overall −3.0 are therefore mostly a matter of when the server misbehaved in each stream. Its interval includes zero, and on the answers where both the bare answer and the proposal finished cleanly the corrector loses 4.6 points, with an interval that also includes zero. With this server, Gemma cannot be used to judge a strategy. The earlier sampling test (`runs/2026-11-26_gemma_sampling.py`) found no setting that removes the garbling, so it most likely comes from the CSCS deployment.

## Cost

| Model | Median seconds per answer, bare (runs 1 / 2 / 3) | Correct | Median answer characters, bare | Correct |
|---|---|---|---|---|
| DeepSeek | 86 / 96 / 89 | 152 / 233 / 190 | 1,032 / 1,128 / 1,076 | 1,236 / 1,235 / 1,247 |
| Qwen | 107 / 107 / 99 | 192 / 215 / 167 | 2,504 / 2,478 / 2,504 | 2,630 / 2,746 / 2,745 |
| Gemma | 21 / 29 / 19 | 96 / 112 / 66 | 3,335 / 3,379 / 3,300 | 3,893 / 3,411 / 3,411 |
| Apertus | 10 / 12 / 9 | 28 / 32 / 25 | 2,326 / 2,228 / 1,985 | 3,056 / 2,937 / 2,925 |

Correct makes two requests per answer, plus the continuations, and takes about twice as long for DeepSeek and Qwen and three to four times as long for Gemma and Apertus. A night of both arms took about 5.5 hours of answers and 3 hours of grading.

## Against the earlier runs

The same 241 parts, mean over runs, each model shown the figures. Only the two arms of this page ran in the same nights; every other row comes from another night, so differences between rows include the server's speed.

| Configuration | Runs | DeepSeek | Qwen | Gemma | Apertus |
|---|---|---|---|---|---|
| v3, bare + concise ([benchmark-v3](benchmark-v3.md)) | 2 | 64.3 | 66.7 | 19.8 | 18.5 |
| correct + concise ([correct-v3](correct-v3.md)) | 2 | 74.6 | 67.7 | 24.1 | 19.0 |
| bare + continue (this page) | 3 | 82.9 | 66.4 | 31.1 | 18.4 |
| **correct + continue** (this page) | 3 | **85.9** | **67.9** | 28.1 | **19.5** |
| bare + continue, RAG run (`rag` branch) | 5 | 83.9 | 66.3 | 27.5 | 17.7 |
| bare + continue + course excerpts, RAG run (`rag` branch) | 5 | 86.7 | 69.0 | 28.9 | 21.0 |

- **The continuation is the largest lever, for DeepSeek only:** about 18 points over v3's concise, because it finishes the answers DeepSeek used to lose empty at the time limit. Qwen, Gemma and Apertus barely change.
- **This page's bare+continue agrees with the RAG run's**, run on other nights: 82.9 against 83.9 for DeepSeek and 66.4 against 66.3 for Qwen.
- **The corrector and the course excerpts gain about as much** for DeepSeek and Qwen, 1.5 to 3 points each; they have not been combined.

## What this means for the next steps

- **The corrector is a small, real gain for DeepSeek** (+3 points) and a smaller one for Apertus (+1), at twice the time or more. For Qwen it is not worth the time on present evidence.
- **The comparison design works:** with both arms in the same night, the runs agree on the sign for DeepSeek and Apertus, and the bare arm reproduces the RAG run's baseline within a point.
- **Gemma needs a working server** before any harness can be judged on it.

## Limits

- **Drafts.** The problems are not reviewed yet.
- **Three runs.** Qwen's sign flipped in one of them; a fourth or fifth run would settle whether its +1.5 is real.
- **Run 2 ran in the day**, with many server errors, the Mac asleep twice and 28 answers given hours later, in other launches. Both arms were affected alike, and its differences are in line with runs 1 and 3.
- **The grader** grades DeepSeek's own answers, and was not checked against reference grades in its 1017 version.
- **The decomposition** by how the answers ended and the per-exam Gemma scores were computed from the same answer and grade files, not by a script in the repository.

## How to reproduce

The answers and grades come from [`runs/2026-12-08_correct_continue.sh`](../../runs/2026-12-08_correct_continue.sh) with `RUN=1`, `2` and `3`. [`runs/rebuild_figures_v3.sh`](../../runs/rebuild_figures_v3.sh) rebuilds both reports, the charts of the correct report and the comparison by [`runs/2026-12-09_correct_continue.py`](../../runs/2026-12-09_correct_continue.py), and copies the charts into `docs/results/figures/correct-continue/`.

## The scores with correct and the continuation

The charts of v3, for the correct+continue runs: answers, score without figures, points, parts with figures, kinds of answer and exams.

![Answers asked, written and graded per model](figures/correct-continue/coverage.png)

![Score of each model on the parts without figures](figures/correct-continue/overall.png)

![Points earned and lost by each model](figures/correct-continue/points.png)

![Score of each model on parts without and with figures](figures/correct-continue/figures.png)

![Score of each model per kind of answer](figures/correct-continue/types.png)

![Score of each model per exam](figures/correct-continue/by_exam.png)
