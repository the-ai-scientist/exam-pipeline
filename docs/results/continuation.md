# The timeout continuation

In baseline v2, the models that reason before they answer often reached the time limit while still reasoning, so their answer was empty and scored 0 ([failure modes](failure-modes.md)). Whether a request reaches the limit depends on how long the model reasons and on the server's throughput, which changes from one day to the next ([inference constraints](../benchmark.md#inference-constraints)), so these empty answers measure the servers as much as the models. The timeout continuation, the first component we added to the harness, gives a timed-out answer a second request with the question and the model's reasoning so far, and asks for the final answer at once ([harnesses.md](../harnesses.md#the-timeout-continuation) shows the request). This page asks how many of the lost answers one continuation recovers and how much the scores change.

**In short.** With one continuation allowed after a timeout, all six models finished more of their answers, but finishing more answers and earning more points are different outcomes. The four models that reason before they answer, Kimi K2.7, GLM-5.3 Flash, DeepSeek V4.1 Flash and Qwen 3.6 35B, gained between 4.4 and 31.6 pp on the 278 questions (4.6 to 34.1 pp on the 241 questions without physics, which the later experiments use), all statistically significant, largely by recovering answers that had been empty. Gemma's and Apertus's scores changed by less than 1 pp, because their timed-out answers already contained text that was graded. The gains are on the questions with figures, where most of the timeouts are.

## How it was measured

On the night of 14 November all six models were given the 278 questions of baseline v2 again. The first request of each answer ran under v2's conditions: the same prompt and figures, a limit of 48,000 tokens, and 590 seconds per request (290 for Gemma and Apertus 70B). Only the 331 answers whose first request timed out got a second request, the continuation, with a budget of its own of the same size; the answers that finished in the first request were reused unchanged. Gemma, Qwen and Apertus 70B made two runs and Kimi, GLM and DeepSeek one, to keep the night short.

Both configurations are scored on the same initial model responses. Without the continuation, a timed-out response is graded as it was when its first request stopped, as the model's final answer would have been; with the continuation, the same answer is graded once continued. Reusing the first response removes the variation that generating it again would add. The results are therefore the gain from allowing one continuation after a timeout, not a comparison with a single longer request or another way of spending the same compute.

An answer counts as finished when the model ended it by itself. A truncated answer, which timed out while the model was writing it, is graded on the text it contains, and an empty one scores 0. The grader is DeepSeek V4.1 Flash given the figures ([graders.md](graders.md)). The differences are in percentage points (pp), with 95% confidence intervals from a paired bootstrap over the problems. We call a difference statistically significant when its interval excludes zero ([details](../benchmark.md#scores-and-statistics)).

## Results

![Answers finished and score, without and with the continuation](figures/harness-1/rerun_before_after.png)

<sub><i>The share of each model's answers that finished (left) and its score (right) on the 278 questions across 11 exams, with the first response only (grey ring) and with one continuation allowed (blue dot).</i></sub>

| Model | Answers | Finished, without → with | Empty, without → with | Score, without → with | Difference (pp) | 95% CI |
|---|---|---|---|---|---|---|
| Kimi K2.7 | 278 | 194 → 236 | 81 → 0 | 46.6 → 78.2 | +31.6 | +22.4 to +39.5 |
| GLM-5.3 Flash | 278 | 217 → 259 | 60 → 19 | 54.5 → 75.6 | +21.1 | +13.3 to +28.7 |
| DeepSeek V4.1 Flash | 278 | 247 → 278 | 31 → 0 | 71.0 → 84.9 | +13.9 | +7.2 to +21.3 |
| Gemma 4 31B | 556 | 502 → 528 | 0 → 0 | 30.6 → 30.9 | +0.3 | −0.6 to +1.0 |
| Qwen 3.6 35B | 556 | 496 → 556 | 40 → 0 | 64.0 → 68.3 | +4.4 | +2.5 to +6.2 |
| Apertus v1.5 70B | 556 | 515 → 543 | 0 → 0 | 19.1 → 19.1 | 0.0 | −0.3 to +0.3 |

<sub><i>Score in % of the maximum points. One answer of DeepSeek got no valid grade and is left out of both configurations. Differences are computed before rounding.</i></sub>

Over the six models, 2,171 of the 2,502 answers finished in the first request and 2,400 with the continuation, and the empty answers fell from 212 to 19. Producing text and finishing are not the same: Kimi's empty answers fell from 81 to 0, but 42 of its continued answers timed out again and were graded on their partial text.

The four models whose score rises are the ones that reason before they answer. When their first request times out, the answer is usually still empty and scores 0, so the continuation gives it a first chance to earn points, although not every continued answer earns them. Gemma and Apertus write their working directly into the answer, so a timed-out answer already contained text that was graded, and they finished more answers with little change in their scores. The gains were concentrated on the questions with figures, where most of the timeouts are, and on the questions without figures no model changed by more than 2 pp.

<details>
<summary>How the answers ended</summary>

![How each model's answers ended with the continuation](figures/harness-1/rerun_finish.png)

<sub><i>Each bar splits a model's answers by how they ended, in % of its answers. "Timed out again, with text" are continued answers that reached the time limit while still being written; they are graded on what they contain.</i></sub>

On the questions with figures, Kimi's score rises from 36.1% to 75.6%, GLM's from 45.7% to 71.9%, DeepSeek's from 65.4% to 82.8% and Qwen's from 58.1% to 63.5%.

Kimi finished half of its 84 continued answers. The other 42 were still being written when the continuation reached 590 seconds, at a median of about 37,000 characters, because with thinking switched off Kimi writes its working into the answer. They earned 54% of their points, against 74% for the continued answers that finished. GLM did not switch its thinking off: it reasoned again in all 61 of its continuations and left 19 answers empty after twice 590 seconds. The continuations of DeepSeek and Qwen took a median of 15 and 42 seconds.

28 of Gemma's 54 continued answers and 13 of Apertus's 41 timed out a second time. Since the continuation writes the answer again, a second timeout can leave less text than the first one did: Gemma's 28 answers went from 6 to 1 rubric points this way, while its 26 continued answers that finished went from 0.5 to 10.

</details>

## Without the physics exam

From v3 on (23 November), the benchmark leaves out the physics exam ([benchmark.md](../benchmark.md#the-exams)). On the remaining 241 questions, which every later experiment uses, the comparison becomes:

![Change in score with the continuation on the 241 questions, per model](figures/harness-1/continuation_change.png)

<sub><i>The chart of the README: the change in score on the 241 questions without physics, on the same initial model responses, with 95% confidence intervals from resampling the 86 exam problems.</i></sub>

| Model | Runs | Score, without → with | Difference (pp) | 95% CI |
|---|---|---|---|---|
| Kimi K2.7 | 1 | 42.7 → 76.8 | +34.1 | +24.6 to +42.4 |
| GLM-5.3 Flash | 1 | 51.3 → 73.9 | +22.7 | +14.8 to +30.9 |
| DeepSeek V4.1 Flash | 1 | 69.1 → 84.1 | +14.9 | +7.9 to +22.5 |
| Gemma 4 31B | 2 | 30.5 → 30.6 | +0.1 | −0.8 to +0.8 |
| Qwen 3.6 35B | 2 | 61.8 → 66.4 | +4.6 | +2.6 to +6.5 |
| Apertus v1.5 70B | 2 | 17.5 → 17.6 | +0.1 | −0.2 to +0.3 |

Every model scores a little lower than on all 278 questions, but the differences change by at most 2.5 pp, so leaving out physics does not change the findings.

## Limits

- **Uneven runs.** Kimi, GLM and DeepSeek made one run, the other models two. The intervals reflect the variation across problems, given the observed runs; they do not cover the variation between runs or between gradings.
- **A different night than v2.** This matters for comparisons with v2: on this night Qwen's first request timed out in 60 of its 556 answers, against 2 in v2. With the first request alone, each model still scores within about 6 pp of its v2 score.
- **Answers that time out twice.** Kimi's 42 answers that timed out again are graded on an incomplete text. A second continuation (`--continuations 2`) is implemented but was not evaluated.
- **The token limit.** No answer reached 48,000 tokens in this run. With more time some of GLM's answers would stop at the token limit instead, and the continuation does not continue those, since that would only raise the token budget.
- **The grader** is DeepSeek, which also grades its own answers ([benchmark.md](../benchmark.md#limits)).

## What came next

Since 25 November the continuation is a harness component that any strategy can use (`--continuations 1`, named `continue`). Every experiment from 27 November on uses it in all its configurations; the concise-prompt experiment (v3) and the corrector's first run, on 23 and 24 November, did not. From v3 on, the harness work kept four models and left out Kimi and GLM ([benchmark.md](../benchmark.md#the-models)).

## The first measurement

A pilot on 11 November chose the form of the continuation. On 15 questions that Kimi K2.7 had left empty in v2, it scored 71% when asked to answer at once (mode `conclude`). It scored 43% when allowed to keep reasoning (mode `think`), because half of these answers timed out again. Every later run used `conclude`. A first run on 12 November re-sent only the 429 answers of v2 whose request had timed out, and part of its gain came from answers that simply finished in time on the second attempt, which is why the comparison above scores the same initial responses in both configurations ([runs/README.md](../../runs/README.md#the-timeout-continuation-continuationmd) lists its scripts).

## How to reproduce

```bash
# all six models are given every question, and an answer is continued once if it timed out; both configurations are graded
zsh runs/2026-11-14_harness1_rerun.sh
# the tables and the two charts
uv run python runs/2026-11-15_harness1_rerun_compare.py --charts docs/results/figures/harness-1
# the same on the 241 questions without physics
uv run python runs/2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing
# the README's two charts: this change, and the combined harness
uv run python runs/2026-12-10_readme_figures.py
```

The last script sends no request; for the combined-harness chart it reads the tables written by [`runs/2026-12-10_2x2.py`](../../runs/2026-12-10_2x2.py).

The first script ran on the branch `continuation`, before the continuation became a harness component, and works only there. Everything is written to `results/harness-1/`, which is not in the repository.
