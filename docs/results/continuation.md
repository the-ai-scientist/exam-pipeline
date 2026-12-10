# The continuation

The [failure modes](failure-modes.md) of baseline v2 showed that the strongest models lost more points to empty answers than to wrong ones on calculations, drawings and parts with figures. Almost all of these answers were empty because the model was still reasoning when the time limit stopped its request. Kimi K2.7 left 179 of its 556 answers empty this way, GLM-5.3 Flash 122 and DeepSeek V4.1 Flash 34. The time limit comes from the servers and depends on how busy they are, so it is not something the benchmark should measure.

The continuation, the first component we added to the harness, removes most of this effect. When a request is cut off at the time limit, a second request hands the model its own reasoning so far and asks for the final answer at once ([harnesses.md](../harnesses.md#the-continuation) shows the request). This page compares, on the same answers, how many answers each model finishes and how many points it earns with and without it.

**In short.** With one continuation, the models that reason before they answer finish between 85% (Kimi) and all of their answers, and their scores rise: Kimi's by 31.6 points, GLM's by 21.1, DeepSeek's by 13.9 and Qwen's by 4.4, all with intervals that exclude zero. On the 241 parts of the ten exams that the later experiments use, the rises are 34.1, 22.7, 14.9 and 4.6 points ([without the physics exam](#without-the-physics-exam)). Gemma and Apertus finish more answers too, but their scores do not change, because their cut-off answers already contained text that was graded. The gains are on the parts with figures, where most of the cut-off answers are.

## How it was measured

On the night of 14 November every model answered every part of baseline v2 with one continuation ([script](../../runs/2026-11-14_harness1_rerun.sh)). The first request of each answer ran under v2's conditions: the same 278 parts, prompt, figures and limit of 48,000 tokens, and 590 seconds per request (290 for Gemma and Apertus 70B, whose server stops requests at five minutes). The continuation had the same time limit. Gemma, Qwen and Apertus 70B made two runs, and Kimi, GLM and DeepSeek one, to keep the night short.

Both sides of the comparison come from the same answers ([script](../../runs/2026-11-15_harness1_rerun_compare.py)):

- **Before** is the first request alone. When an answer was cut off, its first request was saved and graded on its own, as the model would have handed it in without the continuation.
- **After** is the same answer once continued.

An answer that finished in the first request is the same on both sides, so the difference depends neither on how busy the servers were that night nor on a second try. An answer counts as finished when the model ended it by itself. A cut-off answer is graded on the text it contains, and an empty one scores 0. The grader is DeepSeek V4.1 Flash 1017 shown the figures, the name under which the server has listed v2's grader since 11 November ([check of the new name](graders.md#the-graders-new-name)).

The 2,502 answers came in within seven hours. 81 requests ended without a reply, 80 of them on RCP, and were asked again by later passes of the script. 331 answers were cut off in the first request and continued.

## Results

![Answers finished and score, before and after the continuation](figures/harness-1/rerun_before_after.png)

<sub><i>For each model, the share of its answers that finished (left) and its score on all parts (right). The grey ring is the first request alone, the blue dot the same answer with the continuation.</i></sub>

| Model | Answers | Finished, before → after | Empty, before → after | Score, before → after | Difference | 95% interval |
|---|---|---|---|---|---|---|
| Kimi K2.7 | 278 | 194 → 236 | 81 → 0 | 46.6 → 78.2 | +31.6 | +22.4 to +39.5 |
| GLM-5.3 Flash | 278 | 217 → 259 | 60 → 19 | 54.5 → 75.6 | +21.1 | +13.3 to +28.7 |
| DeepSeek V4.1 Flash 1017 | 278 | 247 → 278 | 31 → 0 | 71.0 → 84.9 | +13.9 | +7.2 to +21.3 |
| Gemma 4 31B | 556 | 502 → 528 | 0 → 0 | 30.6 → 30.9 | +0.3 | −0.6 to +1.0 |
| Qwen 3.6 35B | 556 | 496 → 556 | 40 → 0 | 64.0 → 68.3 | +4.4 | +2.5 to +6.2 |
| Apertus v1.5 70B | 556 | 515 → 543 | 0 → 0 | 19.1 → 19.1 | 0.0 | −0.3 to +0.3 |

<sub><i>Score in % of the maximum points. One answer of DeepSeek got no valid grade and is left out on both sides.</i></sub>

Over the six models, 2,171 of the 2,502 answers finished in the first request and 2,400 with the continuation, and the empty answers fell from 212 to 19. DeepSeek and Qwen finished every answer.

The four models whose score rises are the ones that reason before they answer. When their first request is cut off, the answer is usually still empty, so every answer that the continuation finishes brings points that were entirely lost before. Gemma and Apertus write their working directly into the answer, so a cut-off answer already contained text that was graded, and finishing it earned little more.

The gains are on the parts with figures, where most of the cut-off answers are. On these parts Kimi's score rises from 36.1% to 75.6%, GLM's from 45.7% to 71.9%, DeepSeek's from 65.4% to 82.8% and Qwen's from 58.1% to 63.5%. On the parts without figures no model changes by more than 2 points.

![How each model's answers ended with the continuation](figures/harness-1/rerun_finish.png)

<sub><i>Each bar splits a model's answers by how they ended, in % of its answers. Light blue answers finished in the first request, mid blue ones after the continuation, dark blue ones were cut off again while the continuation was being written, and grey ones stayed empty.</i></sub>

Not every continued answer finishes. Kimi finished half of its 84 continued answers. The other 42 were still being written when the continuation reached 590 seconds, at about 37,000 characters in the median, because with thinking switched off Kimi writes its working into the answer. They are graded on what they contain and earned 54% of their points, against 74% for the continued answers that finished. GLM did not switch its thinking off: it reasoned again in all 61 of its continuations and left 19 answers empty after twice 590 seconds. The continuations of DeepSeek and Qwen were short, 15 and 42 seconds in the median, so their reasoning was almost complete when the first request was stopped.

28 of Gemma's 54 continued answers and 13 of Apertus's 41 were cut off a second time. Since the continuation writes the answer again, a second cut can leave less than the first one did: Gemma's 28 answers lost 5 points this way, while its 26 continued answers that finished gained 9.5.

## Without the physics exam

From baseline v3 on, the benchmark leaves out the physics exam ([benchmark.md](../benchmark.md#the-exams)). On the remaining 241 parts the comparison becomes:

![Change in score with the continuation on the 241 parts, per model](figures/harness-1/continuation_change.png)

<sub><i>The same chart as in the README: the change on the same initial responses, with its 95% interval over the 86 problems.</i></sub>

| Model | Runs | Score, before → after | Difference | 95% interval |
|---|---|---|---|---|
| Kimi K2.7 | 1 | 42.7 → 76.8 | +34.1 | +24.6 to +42.4 |
| GLM-5.3 Flash | 1 | 51.3 → 73.9 | +22.7 | +14.8 to +30.9 |
| DeepSeek V4.1 Flash 1017 | 1 | 69.1 → 84.1 | +14.9 | +7.9 to +22.5 |
| Gemma 4 31B | 2 | 30.5 → 30.6 | +0.1 | −0.8 to +0.8 |
| Qwen 3.6 35B | 2 | 61.8 → 66.4 | +4.6 | +2.6 to +6.5 |
| Apertus v1.5 70B | 2 | 17.5 → 17.6 | +0.1 | −0.2 to +0.3 |

Every model scores a little lower than on all 278 parts, before and after, while the differences move by at most 2.5 points. Leaving out physics therefore does not change what the continuation does. These answers used v2's prompt on another night than v3, so their scores cannot be set beside those of v3, only their differences.

## Limits

- **One run** for Kimi, GLM and DeepSeek. The intervals come from a paired bootstrap over the problems and do not cover the variation between runs or of the grader.
- **Another night than v2.** RCP was busier than during v2: Qwen was cut off in 60 of its 556 answers, against 2 in v2. With the first request alone, each model still scores within about six points of its v2 score.
- **Answers cut off twice.** Kimi's 42 answers that were cut off again are graded on an incomplete text. A second continuation (`--continuations 2`) is built but was not measured.
- **The token limit.** No answer reached 48,000 tokens in this run. With more time some of GLM's answers would stop at the token limit instead, and the continuation does not continue those, since that would only raise the token budget.
- **The grader** is DeepSeek, which also grades its own answers, and the problems are unreviewed drafts.

## What came next

Since 25 November the continuation is a component of the harnesses that any strategy can use (`--continuations 1`, named `continue`). From v3 on, the harness work kept four models and left Kimi and GLM out ([benchmark.md](../benchmark.md#the-models)). Baseline v3, which ran two days before that, tried the concise note instead of the continuation, and it did not prevent the empty answers ([baseline.md](baseline.md#baseline-v3-the-concise-note)), and every experiment from 25 November on uses the continuation in all its harnesses. In December, DeepSeek scored about 18 points more with the continuation than it had with the concise note in v3, though on other nights ([corrector.md](corrector.md#against-the-other-experiments)).

## The first measurement

A first run on 12 November asked again only the 429 answers that v2 had lost to the time limit, and compared the new scores with v2's. Kimi gained 34 points in that comparison, GLM 16, DeepSeek 10 and Gemma 4. About 29% of that gain came from answers that simply finished in time on the second try, on a night when the servers were faster, which is why the comparison above uses the same answers on both sides. The report of that run, of the pilot that chose the mode of the continuation and of the check of the grader's new name is in the [archive](../archive/harness-1-first-run.md).

## How to reproduce

```bash
caffeinate -is zsh runs/2026-11-14_harness1_rerun.sh    # every model answers every part with one continuation, and both sides are graded
uv run python runs/2026-11-15_harness1_rerun_compare.py --charts docs/results/figures/harness-1    # the tables and the two charts
uv run python runs/2026-11-15_harness1_rerun_compare.py --exclude-exam physik-bauing    # the same on the 241 parts of v3
```

The first script ran on the branch `continuation`, before the continuation became a component of the harnesses, and works only there, since it reads that branch's answer files. On `main` the same options of `solve` save the answers under `<model>~bare+continue-images/`. Everything is written to `results/harness-1/`, which is not in the repository.
