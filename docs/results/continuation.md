# The timeout continuation

The [failure modes](failure-modes.md) of baseline v2 showed that on calculations, drawings and questions with figures, the strongest models lost more points to empty answers than to wrong ones. Almost all of these answers were empty because the model was still reasoning when its request reached the time limit. Kimi K2.7 left 179 of its 556 answers empty this way, GLM-5.3 Flash 122 and DeepSeek V4.1 Flash 34. The limit itself is fixed, but whether a request reaches it depends on how long the model reasons and on the server's throughput, which changes from one day to the next ([inference constraints](../benchmark.md#inference-constraints)). These empty answers therefore measure the servers as much as the models.

The timeout continuation, the first component we added to the harness, is meant to reduce this effect. When a request times out, a second request gives the model the question and its own reasoning so far, and asks for the final answer at once ([harnesses.md](../harnesses.md#the-timeout-continuation) shows the request). This page asks how many of the lost answers one continuation recovers and how much the scores change, by scoring the same initial model responses with and without it.

**In short.** When one continuation is allowed after a timeout, the models that reason before they answer finish between 85% (Kimi) and 100% of their answers, and their scores rise: Kimi's by 31.6 pp, GLM's by 21.1 pp, DeepSeek's by 13.9 pp and Qwen's by 4.4 pp, all statistically significant. On the 241 questions of the ten exams that the later experiments use, the rises are 34.1, 22.7, 14.9 and 4.6 pp ([without the physics exam](#without-the-physics-exam)). Gemma and Apertus finish more answers too, but their scores change by less than 1 pp, because their timed-out answers already contained text that was graded. The gains are on the questions with figures, where most of the timeouts are.

## How it was measured

On the night of 14 November every model answered every question of baseline v2 with one continuation ([script](../../runs/2026-11-14_harness1_rerun.sh)). The first request of each answer ran under v2's conditions: the same 278 questions, prompt and figures, a limit of 48,000 tokens, and 590 seconds per request (290 for Gemma and Apertus 70B, whose server ends requests at five minutes). The continuation had a budget of its own of the same size. Gemma, Qwen and Apertus 70B made two runs and Kimi, GLM and DeepSeek one, to keep the night short.

Both configurations are scored on the same initial model responses ([script](../../runs/2026-11-15_harness1_rerun_compare.py)):

- **Without the continuation** is the first request alone. When a request timed out, its response was saved and graded on its own, as the model's final answer would have been without the continuation.
- **With the continuation** is the same answer once continued.

Reusing the first response removes the variation that generating it again would add: an answer that finished in the first request is identical in both configurations. The continuation itself was generated under that night's server conditions, with its own budget. The results are therefore the gain from allowing one continuation after a timeout. The experiment did not compare this with a single longer request or with another way of spending the same compute.

An answer counts as finished when the model ended it by itself. A truncated answer, which timed out while the model was writing it, is graded on the text it contains, and an empty one scores 0. An answer can therefore contain text without being finished, and be finished without earning points. The grader is DeepSeek V4.1 Flash given the figures, under the name DeepSeek-V4.1-Flash-1017 that the server has used for v2's grader since 11 November ([check of the new name](graders.md#the-graders-new-name)). The differences are in percentage points (pp), with 95% confidence intervals from a paired bootstrap over the problems. We call a difference statistically significant when its interval excludes zero ([details](../benchmark.md#scores-and-statistics)).

The 2,502 answers came in within seven hours. 81 requests ended without a reply, 80 of them on RCP, and were sent again by later passes of the script. 331 answers timed out in the first request and were continued.

## Results

![Answers finished and score, without and with the continuation](figures/harness-1/rerun_before_after.png)

<sub><i>For each model, the share of its answers that finished (left) and its score on all questions (right). The grey ring is the first request alone, the blue dot the same answer with the continuation.</i></sub>

| Model | Answers | Finished, without → with | Empty, without → with | Score, without → with | Difference (pp) | 95% CI |
|---|---|---|---|---|---|---|
| Kimi K2.7 | 278 | 194 → 236 | 81 → 0 | 46.6 → 78.2 | +31.6 | +22.4 to +39.5 |
| GLM-5.3 Flash | 278 | 217 → 259 | 60 → 19 | 54.5 → 75.6 | +21.1 | +13.3 to +28.7 |
| DeepSeek V4.1 Flash | 278 | 247 → 278 | 31 → 0 | 71.0 → 84.9 | +13.9 | +7.2 to +21.3 |
| Gemma 4 31B | 556 | 502 → 528 | 0 → 0 | 30.6 → 30.9 | +0.3 | −0.6 to +1.0 |
| Qwen 3.6 35B | 556 | 496 → 556 | 40 → 0 | 64.0 → 68.3 | +4.4 | +2.5 to +6.2 |
| Apertus v1.5 70B | 556 | 515 → 543 | 0 → 0 | 19.1 → 19.1 | 0.0 | −0.3 to +0.3 |

<sub><i>Score in % of the maximum points. One answer of DeepSeek got no valid grade and is left out of both configurations.</i></sub>

Over the six models, 2,171 of the 2,502 answers finished in the first request and 2,400 with the continuation, and the empty answers fell from 212 to 19. DeepSeek and Qwen finished every answer. Producing text and finishing are not the same: Kimi's empty answers fell from 81 to 0, but only 42 more of its answers finished, while the other 42 continued answers were cut off again and graded on their partial text.

The four models whose score rises are the ones that reason before they answer. When their first request times out, the answer is usually still empty and scores 0, so the continuation gives it a first chance to earn points, although not every continued answer earns them. Gemma and Apertus write their working directly into the answer, so a timed-out answer already contained text that was graded, and they finished more answers with little change in their scores.

The gains are on the questions with figures, where most of the timeouts are. On these questions Kimi's score rises from 36.1% to 75.6%, GLM's from 45.7% to 71.9%, DeepSeek's from 65.4% to 82.8% and Qwen's from 58.1% to 63.5%. On the questions without figures no model changes by more than 2 pp.

![How each model's answers ended with the continuation](figures/harness-1/rerun_finish.png)

<sub><i>Each bar splits a model's answers by how they ended, in % of its answers. Light blue answers finished in the first request, mid blue ones after the continuation, dark blue ones timed out again while the continuation was being written, and grey ones stayed empty.</i></sub>

Not every continued answer finishes. Kimi finished half of its 84 continued answers. The other 42 were still being written when the continuation reached 590 seconds, at a median of about 37,000 characters, because with thinking switched off Kimi writes its working into the answer. They are graded on what they contain and earned 54% of their points, against 74% for the continued answers that finished. GLM did not switch its thinking off: it reasoned again in all 61 of its continuations and left 19 answers empty after twice 590 seconds. The continuations of DeepSeek and Qwen took a median of 15 and 42 seconds, so their reasoning was almost complete when the first request was stopped.

28 of Gemma's 54 continued answers and 13 of Apertus's 41 timed out a second time. Since the continuation writes the answer again, a second timeout can leave less text than the first one did: Gemma's 28 answers went from 6 to 1 rubric points this way, while its 26 continued answers that finished went from 0.5 to 10.

## Without the physics exam

From v3 on (23 November), the benchmark leaves out the physics exam ([benchmark.md](../benchmark.md#the-exams)). On the remaining 241 questions, which every later experiment uses, the comparison becomes:

![Change in score with the continuation on the 241 questions, per model](figures/harness-1/continuation_change.png)

<sub><i>The same chart as in the README: the change on the same initial model responses, with its 95% confidence interval over the 86 problems.</i></sub>

| Model | Runs | Score, without → with | Difference (pp) | 95% CI |
|---|---|---|---|---|
| Kimi K2.7 | 1 | 42.7 → 76.8 | +34.1 | +24.6 to +42.4 |
| GLM-5.3 Flash | 1 | 51.3 → 73.9 | +22.7 | +14.8 to +30.9 |
| DeepSeek V4.1 Flash | 1 | 69.1 → 84.1 | +14.9 | +7.9 to +22.5 |
| Gemma 4 31B | 2 | 30.5 → 30.6 | +0.1 | −0.8 to +0.8 |
| Qwen 3.6 35B | 2 | 61.8 → 66.4 | +4.6 | +2.6 to +6.5 |
| Apertus v1.5 70B | 2 | 17.5 → 17.6 | +0.1 | −0.2 to +0.3 |

Every model scores a little lower than on all 278 questions, with and without the continuation, while the differences change by at most 2.5 pp, so in these runs leaving out physics preserves the qualitative findings. These answers used v2's prompt on a different night than the concise-prompt experiment (v3), so any comparison with v3's scores is only descriptive.

## Limits

- **One run** for Kimi, GLM and DeepSeek. The intervals come from a paired bootstrap over the problems and do not cover the variation between runs or between gradings.
- **A different night than v2.** RCP was busier than during v2: Qwen timed out in 60 of its 556 answers, against 2 in v2. With the first request alone, each model still scores within about 6 pp of its v2 score.
- **Answers that time out twice.** Kimi's 42 answers that timed out again are graded on an incomplete text. A second continuation (`--continuations 2`) is implemented but was not evaluated.
- **The token limit.** No answer reached 48,000 tokens in this run. With more time some of GLM's answers would stop at the token limit instead, and the continuation does not continue those, since that would only raise the token budget.
- **The grader** is DeepSeek, which also grades its own answers, and the converted problems have not yet been reviewed against the original exams ([benchmark.md](../benchmark.md#limits)).

## What came next

Since 25 November the continuation is a harness component that any strategy can use (`--continuations 1`, named `continue`). From v3 on, the harness work kept four models and left out Kimi and GLM ([benchmark.md](../benchmark.md#the-models)). The concise-prompt experiment (v3), which ran two days earlier, tried the concise note instead of the continuation, and the note did not prevent the empty answers ([baseline.md](baseline.md#the-concise-prompt-experiment-v3)). Every experiment from 25 November on uses the continuation in all its configurations. In December, DeepSeek scored about 19 pp more with the continuation than it had with the concise note in v3, a descriptive comparison of runs with different prompts on different nights, not of the same responses ([corrector.md](corrector.md#against-the-other-experiments)).

## The first measurement

A first run on 12 November re-sent only the 429 answers that v2 had lost to the time limit, and compared the new scores with v2's. Kimi gained 34 pp in that comparison, GLM 16, DeepSeek 10 and Gemma 4. About 29% of that gain came from answers that simply finished in time on the second attempt, on a night when the servers were faster, which is why the comparison above scores the same initial responses in both configurations. The scripts of that run and of the pilot that chose how the continuation asks for the answer are listed in [runs/README.md](../../runs/README.md).

## How to reproduce

```bash
zsh runs/2026-11-14_harness1_rerun.sh    # every model answers every question with one continuation, and both configurations are graded
uv run python runs/2026-11-15_harness1_rerun_compare.py --charts docs/results/figures/harness-1    # the tables and the two charts
uv run python runs/2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing    # the same on the 241 questions of v3
uv run python runs/2026-12-10_readme_figures.py    # the README's two charts: this change, and the combined harness
```

The last script sends no request. Besides the scores of the comparison on the 241 questions, it reads the saved `results/2x2/scores.csv` and `effects.csv` of [`runs/2026-12-10_2x2.py`](../../runs/2026-12-10_2x2.py) for the combined-harness chart.

The first script ran on the branch `continuation`, before the continuation became a harness component, and works only there, since it reads that branch's answer files. On `main` the same options of `solve` save the answers under `<model>~bare+continue-images/`. Everything is written to `results/harness-1/`, which is not in the repository. The scripts that send requests run for hours, so the computer must not go to sleep ([runs/README.md](../../runs/README.md)).
