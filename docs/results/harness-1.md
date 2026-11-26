# Harness 1: continuing answers cut off at the time limit

After check-in #2 the project moved on to its second part, the harness: tools around the models that help them answer, added one at a time and each measured against [baseline v2](benchmark-v2.md). The [failure modes](failure-modes.md) of v2 showed that the strong models lose more points to empty answers than to wrong ones on calculations, drawings and parts with figures, and that almost all of these answers come from the time limit: the model was still reasoning when its request was stopped, and had not written anything yet. Kimi K2.7 left 179 of its 556 answers empty this way, GLM-5.3 Flash 122 and DeepSeek V4.1 Flash 34.

The time limit comes from the servers the models run on, and how long a model needs depends on how busy its server is. It is therefore not something the benchmark is meant to measure, and the first tool of the harness removes its effect as far as possible: when a request is cut off, a second request lets the model finish its answer. This page describes the tool and compares, on the same answers, how many answers each model finishes and how many points it earns without and with it.

## The time limit

Two different limits applied in v2 ([benchmark page](benchmark-v2.md#the-time-limit-depends-on-the-server)). CSCS, which runs Kimi, Gemma and the Apertus models, ends every request after ten minutes (five for Gemma and Apertus 70B) and keeps nothing of it, and this limit cannot be raised. RCP, which runs DeepSeek, GLM, Qwen and gpt-oss, had no limit of its own, so the 590 seconds we used there were only our choice. We decided to give each model the limit of its own server rather than a common one. On CSCS the requests stay just under the server's limit, 590 seconds for Kimi and 290 for Gemma and Apertus 70B, and the tool continues what is cut off there. On RCP we first dropped our limit altogether, but two answers of the pilot suggested that RCP now ends requests after about 15 minutes, so the limit there is 880 seconds, with the same tool.

## The tool

With `solve --continuations N`, an answer cut off at the time limit is continued in up to N further requests ([pipeline](../system/pipeline.md#solve)). The continuation sends the question again, with its figures, followed by the model's own reasoning from the cut-off request and the start of its answer if it had begun one. The reasoning goes into the user message rather than into an earlier assistant turn, because the chat templates of reasoning models drop the reasoning of earlier turns. Gemma and the Apertus models send no separate reasoning, so for them the handover is the start of their answer. Only the time limit starts a continuation, since continuing an answer cut off at the token limit would raise the token budget.

The continuation can be asked in two ways. In mode `think`, the model goes on from where its reasoning stopped and then writes its final answer. In mode `conclude`, it is asked to write its final answer at once, and thinking is switched off where the server allows it. In a pilot on 15 parts that Kimi had left empty in v2, the answers earned about 70% of their points with `conclude` and 43% with `think`, because with `think` Kimi used the second request to reason further and half of its answers were cut off again. We therefore use one continuation in mode `conclude`, within the same time limit as the first request.

## How before and after are measured

On the night of 14 November every model answered every part of the benchmark with the tool ([script](../../runs/2026-11-14_harness1_rerun.sh)). The first request of each answer ran under v2's conditions: the same dataset, prompt, figures and limit of 48,000 tokens, and v2's time limits of 590 seconds, or 290 for Gemma and Apertus 70B. RCP also had 590 seconds in this run, so that the first request is the one v2 made. Gemma, Qwen and Apertus 70B made two runs, and Kimi, GLM and DeepSeek one, to keep the night short.

Both sides of the comparison come from the same answers ([script](../../runs/2026-11-15_harness1_rerun_compare.py)). Before is the first request of each answer alone: for an answer that was cut off, the first request was saved on its own and graded, and it is what the model would have handed in without the tool. After is the answer once it was continued. An answer that finished in the first request is the same on both sides. The difference therefore depends neither on how busy the servers were that night nor on a second try.

An answer counts as finished when the model ended it by itself. A cut-off answer is graded on the text it contains, and an empty one scores 0. The grader is DeepSeek-V4.1-Flash-1017 shown the figures, the name under which the server has listed v2's grader since 11 November ([check against v2's grades](../history/archive/harness-1-first-run.md#the-graders-new-name)).

The 2,502 answers arrived within seven hours. 81 requests ended without a reply, 80 of them on RCP, and later passes of the script took them up. 331 answers were cut off in the first request and continued.

## Results

![Answers finished and score, before and after the continuation tool](figures/harness-1/rerun_before_after.png)

The chart shows, for each model, the share of its answers that finished (left) and its score on all parts (right), before and after the continuation. The table gives the same comparison in numbers of answers and points.

| Model | Answers | Finished, before → after | Left empty, before → after | Points, before → after (maximum) | Score, before → after | Difference (95% interval) |
|---|---|---|---|---|---|---|
| Kimi K2.7 | 278 | 194 → 236 | 81 → 0 | 417.5 → 701 (896.5) | 46.6% → 78.2% | +31.6 (22.4 to 39.5) |
| GLM-5.3 Flash | 278 | 217 → 259 | 60 → 19 | 488.75 → 677.5 (896.5) | 54.5% → 75.6% | +21.1 (13.3 to 28.7) |
| DeepSeek V4.1 Flash | 278 | 247 → 278 | 31 → 0 | 632.25 → 755.75 (890.5) | 71.0% → 84.9% | +13.9 (7.2 to 21.3) |
| Gemma 4 31B | 556 | 502 → 528 | 0 → 0 | 548.75 → 553.25 (1,793) | 30.6% → 30.9% | +0.3 (−0.6 to 1.0) |
| Qwen 3.6 35B | 556 | 496 → 556 | 40 → 0 | 1,147 → 1,225.5 (1,793) | 64.0% → 68.3% | +4.4 (2.5 to 6.2) |
| Apertus v1.5 70B | 556 | 515 → 543 | 0 → 0 | 341.75 → 341.75 (1,793) | 19.1% → 19.1% | 0.0 (−0.3 to 0.3) |

**Answers.** Over the six models, 2,171 of the 2,502 answers finished in the first request and 2,400 with the continuation, and the number of empty answers fell from 212 to 19. DeepSeek and Qwen finished every answer. Kimi, GLM and DeepSeek each finished 15 or 11 percentage points more of their answers, and the three models with two runs about 5 to 11 points more.

**Points.** The continuation adds 32 points to Kimi's score, 21 to GLM's, 14 to DeepSeek's and 4 to Qwen's, and the 95% intervals of these four differences exclude zero. These are the models that reason before they answer: when their first request is cut off, the answer is usually still empty, so every answer the continuation finishes brings points that were entirely lost before. Gemma and Apertus 70B finish more answers as well, but their scores do not change. They write their working directly into the answer, so a cut-off answer already contained text that was graded, and finishing it earned little more.

**Parts with figures.** The gains are on the parts with figures, where most of the cut-off answers are. On these parts Kimi's score rises from 36.1% to 75.6%, GLM's from 45.7% to 71.9%, DeepSeek's from 65.4% to 82.8% and Qwen's from 58.1% to 63.5%. On the parts without figures, no model changes by more than 2 points.

![How each model's answers ended with the continuation tool](figures/harness-1/rerun_finish.png)

**Answers that still do not finish.** The second chart shows how the answers ended. Kimi finished half of its 84 continued answers; the other 42 were still being written when the continuation reached 590 seconds, at about 37,000 characters in the median, because with thinking switched off Kimi writes its working into the answer. These answers are graded on what they contain and earned 54% of their points, against 74% for the continued answers that finished. GLM did not switch its thinking off: it reasoned again in all 61 of its continuations and left 19 answers empty after twice 590 seconds. The continuations of DeepSeek and Qwen were short, 15 and 42 seconds in the median, so their reasoning was almost complete when the first request was stopped. 28 of Gemma's 54 continued answers and 13 of Apertus's 41 were cut off a second time. Since the continuation writes the answer again, the new text can be worth less than the first when it is cut off: Gemma's 28 answers lost 5 points this way, while its 26 answers that finished gained 9.5.

**On the 241 parts of baseline v3.** Baseline v3 leaves out the physics exam ([benchmark-v3](benchmark-v3.md)). Without it, the comparison above becomes:

| Model | Runs | Score, before → after | Difference (95% interval) |
|---|---|---|---|
| Kimi K2.7 | 1 | 42.7% → 76.8% | +34.1 (24.6 to 42.4) |
| GLM-5.3 Flash | 1 | 51.3% → 73.9% | +22.7 (14.8 to 30.9) |
| DeepSeek V4.1 Flash | 1 | 69.1% → 84.1% | +14.9 (7.9 to 22.5) |
| Gemma 4 31B | 2 | 30.5% → 30.6% | +0.1 (−0.8 to 0.8) |
| Qwen 3.6 35B | 2 | 61.8% → 66.4% | +4.6 (2.6 to 6.5) |
| Apertus v1.5 70B | 2 | 17.5% → 17.6% | +0.1 (−0.2 to 0.3) |

Every model scores a little lower than on all 278 parts, both before and after, while the differences move by at most 2.5 points (Kimi's, from +31.6 to +34.1), so leaving out physics does not change what the tool does. These answers were given with v2's prompt, without the concise note, on another night than v3, so only the differences carry over: the scores themselves cannot be set beside those of v3. The table comes from the [comparison script](../../runs/2026-11-15_harness1_rerun_compare.py) with `--exclude-exam physik-bauing`.

## Limits

Kimi, GLM and DeepSeek made one run, and the intervals are paired bootstrap intervals over the problems, which do not cover the variation between runs or of the grader. The problems are still unreviewed drafts, as in v2, and DeepSeek's own answers are graded by DeepSeek.

The scores of this night cannot be compared directly with the published scores of v2, because the servers' speed differs from one run to another. RCP was busier than during v2: Qwen was cut off in 60 of its 556 answers, against 2 in v2. With the first request alone, each model still scores within about six points of its v2 score, so the first requests of this night are a reasonable repeat of v2.

The 42 answers of Kimi that were cut off again are graded on an incomplete text. No answer reached the token limit in this run, because at 590 seconds GLM's requests ended before they had used 48,000 tokens; with more time, the token limit stops some of GLM's answers instead, which this tool does not continue.

The grader gave no valid grade for one of DeepSeek's answers, to a part worth 6 points. That answer is left out on both sides, so DeepSeek's maximum is 890.5 points instead of 896.5.

## Next steps

Since 25 November the continuation is a part of the harnesses (`--continuations 1`, named `continue`), so it can be combined with any strategy, with the sandbox and with the concise note ([the continuation](../harnesses/continuation.md)). Baseline v3 and the correct strategy were measured without it, on DeepSeek V4.1 Flash 1017, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B and the 241 parts of ten exams ([benchmark-v3](benchmark-v3.md), [correct-v3](correct-v3.md)). In v3, DeepSeek still lost a quarter of its points to answers cut off before it had written anything, which are the answers the continuation recovers, while Gemma and Apertus, whose cut-off answers already hold text, lost most of their points to wrong answers. The comparison still missing is the continuation with and without the concise note against the bare strategy, on the same night and the same parts.

For Kimi and GLM, two things remain open: a second continuation for the answers that are cut off while they are written (`--continuations 2`, built but not measured), and a continuation that GLM cannot use to reason again. For the final leaderboard we plan to replace the time limit by a budget of tokens, with continuations until the answer is written.

## Earlier measurements

Before this run, a pilot tested the two modes on a few parts, and a first run on 12 November asked again only the 429 answers that v2 had lost to the time limit and compared the scores with v2's. Kimi gained 34 points in that comparison, GLM 16, DeepSeek 10 and Gemma 4. About 29% of the gain came from answers that simply finished in time on the second try, on a night when the servers were faster, and this is why the comparison above was made on the same answers. The report of the pilot, of the check of the grader's new name and of the first run is kept in [the archive](../history/archive/harness-1-first-run.md).

## How to run

```bash
caffeinate -is zsh runs/2026-11-14_harness1_rerun.sh    # every model answers every part with one continuation, and both sides are graded
uv run python runs/2026-11-15_harness1_rerun_compare.py --charts docs/results/figures/harness-1    # the tables and the two charts
uv run python runs/2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing    # the same on the 241 parts of v3
```

The first command ran on the branch `continuation`, before the continuation became a part of the harnesses, and works only there, since it reads that branch's answer files. On `main`, the same solve options save the answers under `<model>~bare+continue-images/`. The script sends the requests and takes a night; started again, it skips the answers and grades that are already saved. Everything is written to `results/harness-1/`, which git ignores: the answers to `rerun/`, the first requests of the continued answers to `rerun-request1/` and the comparison to `rerun-compare/`. The scripts of the pilot and of the first run are listed in [`runs/`](../../runs/README.md).
