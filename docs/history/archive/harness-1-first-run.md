# Harness 1, first measurement: the cut-off answers of v2 asked again (12 November 2026)

> Archived on 15 November 2026: the first report on harness 1, kept as it was written apart from its title and the paths of its links. It compared v2 with a run that asked again only the answers v2 had lost to the time limit. The [current page](../../results/harness-1.md) replaces it with a run in which before and after are measured on the same answers.

After check-in #2 the project moved on to its second part, the harness: tools around the models that help them answer, added one at a time and each measured against [baseline v2](../../results/benchmark-v2.md). The [failure modes](../../results/failure-modes.md) of v2 showed that the strong models lose more points to empty answers than to wrong ones on calculations, drawings and parts with figures, and that almost all of these answers come from the time limit: the model was still reasoning when its request was stopped, and had not written anything yet. Kimi K2.7 left 179 of its 556 answers empty this way, GLM-5.3 Flash 122 and DeepSeek V4.1 Flash 34. The first tool therefore addresses the time limit. This page describes the tool, a pilot on a few parts, and a run on the benchmark that asked again every answer v2 had lost to the time limit, with the scores before and after.

## Two time limits

Two different limits applied in v2 ([benchmark page](../../results/benchmark-v2.md#the-time-limit-depends-on-the-server)). CSCS, which runs Kimi, Gemma and the Apertus models, ends every request after ten minutes (five for Gemma and Apertus 70B) and keeps nothing of it, and this limit cannot be raised. RCP, which runs DeepSeek, GLM, Qwen and gpt-oss, had no limit of its own, so the 590 seconds we used there were only our choice. Since the speed of a model depends on how busy its server is, comparing models from different servers by a common time limit does not make much sense, and we decided to give each model the limit of its own server. On CSCS the requests stay just under the server's limit (590 seconds for Kimi, 290 for Gemma and Apertus 70B) and the tool continues what is cut off there. On RCP we first dropped our limit altogether, but two answers of the pilot suggested that RCP now ends requests after about 15 minutes, so the run on the benchmark used 880 seconds there, with the same tool.

## The tool

With `solve --continuations N`, an answer cut off at the time limit is continued in up to N further requests ([pipeline](../../system/pipeline.md#solve)). The continuation sends the question again, with its figures, followed by the model's own reasoning from the cut-off request and the start of its answer if it had begun one. The reasoning goes into the user message rather than into an earlier assistant turn, because the chat templates of reasoning models drop the reasoning of earlier turns. Gemma and the Apertus models send no separate reasoning, so for them the handover is the start of their answer. Only the time limit starts a continuation, since continuing an answer cut off at the token limit would raise the token budget.

There are two ways of ending the continuation request. In mode `think`, the model is asked to go on from where its reasoning stopped, without starting over, and then to write its final answer. In mode `conclude`, it is asked to write its final answer at once, and thinking is switched off where the server allows it. The answer file records every request (time, finish reason, reasoning and its length, the time until the first token), so that what was handed over can be checked afterwards.

## Pilot

For Kimi, GLM and DeepSeek we drew 15 parts each (11 for DeepSeek) that the model had left empty at the time limit in one or both runs of v2. Kimi answered them with one continuation, once in each mode, and GLM and DeepSeek answered theirs without a time limit. Everything else was as in v2.

| Model and setting | Score on the parts | v2 run 1 / run 2 |
|---|---|---|
| Kimi K2.7, conclude (continuation limited to 300 s) | 68.5% | 5.9% / 16.6% |
| Kimi K2.7, conclude (590 s) | 71.1% | 5.9% / 16.6% |
| Kimi K2.7, think | 42.9% | 5.9% / 16.6% |
| DeepSeek V4.1 Flash, no time limit | 80.0% | 0.0% / 13.4% |
| GLM-5.3 Flash, no time limit | 16.1% | 10.0% / 13.8% |

With `conclude`, every continued answer of Kimi was written and earned about 70% of its points. With `think`, Kimi used the second request to reason further, and half of its answers were cut off again. We therefore chose `conclude`. DeepSeek finished all its parts without a time limit, while 8 of GLM's 15 answers reached the token limit of 48,000 instead, so for GLM the token budget mattered more than the time. On 15 parts and one run, the pilot shows how the tool behaves but not how many points it adds; the scripts and the answer-by-answer comparison are listed at the end.

## The grader's new name

On the evening of the pilot, the server stopped listing DeepSeek V4.1 Flash and began listing DeepSeek-V4.1-Flash-1017, which may be a newer version of the same model. To check whether it grades like the grader of v2, it graded 60 answers of v2 again ([script](../../../runs/2026-11-12_grader_1017_check.py)). On the parts without figures it gave the same points to 29 of 30 answers, about as often as the old name agreed with itself (93–94%); on the parts with figures it gave the same points to 24 of 30, with differences in both directions. We use the new name as the grader from now on. So that before and after are compared under the same grader, the v2 answers that the run below replaced were graded again under the new name ([script](../../../runs/2026-11-14_harness1_before.sh)); only 93 of them had any text, since an empty answer gets 0 without a request.

## The run on the benchmark

On the night of 12 November, every answer of v2 that had been cut off at the time limit was asked again, in the same run as in v2, with one continuation in mode `conclude` ([script](../../../runs/2026-11-12_harness_cutoffs.sh)). These were 429 answers to 154 parts: 185 of Kimi, 126 of GLM, 52 of Gemma, 40 of DeepSeek, 24 of Apertus 70B and 2 of Qwen. The time limits were those of the section above, and the dataset, prompt, figures and token limit were v2's. Answers cut off at the token limit in v2 were not asked again. The run took almost nine hours, grading included. The server ended many open requests at the same moment a few times during the evening, on CSCS and on RCP, and three more passes took them up again, so in the end all 429 answers arrived. All but one were graded; the exception, an answer of Qwen worth 6 points, is left out of the score after. The answers that finished in v2 keep their v2 answer and grade.

Each answer asked again falls in one group, according to how its requests ended:

| Model | Finished in request 1, within v2's limit | Finished in request 1, after v2's limit | Finished after the continuation | Cut off again while writing | Stopped at the token limit | Still empty |
|---|---|---|---|---|---|---|
| Kimi K2.7 | 30 | | 65 | 90 | | |
| GLM-5.3 Flash | 15 | 11 | 40 | | 51 | 9 |
| DeepSeek V4.1 Flash | 18 | 15 | 6 | | 1 | |
| Gemma 4 31B | 51 | | | 1 | | |
| Qwen 3.6 35B | 2 | | | | | |
| Apertus v1.5 70B | 18 | | 4 | 2 | | |

An answer that finished in the first request within v2's limit could also have finished in a plain repeat of v2, because the server was faster or because the new answer needed less reasoning, so it says nothing about the tool. Only RCP had a longer limit than in v2 (880 against 590 seconds), so only GLM and DeepSeek have answers that finished in the first request after v2's limit.

Kimi needed the continuation for 155 of its 185 answers. With thinking switched off, it wrote its working into the answer instead (about 33,000 characters in the median), and 90 of these answers were still being written when the second request reached 590 seconds. They are graded on what they contain and earned 47% of their points, against 76% for the answers that finished after the continuation. The handover was about 37,000 characters long, and the server needed about a second to read it before the first token came. GLM ignored the request to switch thinking off: all 56 of its continuations reasoned again, so for GLM the mode `conclude` worked like `think`. Its 9 answers that are still empty reasoned until 880 seconds in both requests. 44 of its answers reached the token limit in the first request, which the tool does not continue, and 7 more in the continuation. Gemma and Qwen finished almost all their answers in the first request, and Apertus 70B 18 of its 24.

## Results

![Score of each model before and after the continuation tool](../../results/figures/harness-1/before_after.png)

The chart shows each model's score on all 278 parts, over both runs, in v2 and with the answers that harness 1 asked again. Kimi's score rose from 40% to 74%, GLM's from 55% to 71% and DeepSeek's from 67% to 78%, and the 95% intervals of these differences exclude zero. Gemma gained 4 points, while Qwen and Apertus 70B, which had lost almost nothing to the time limit, stay where they were.

For the three models with large gains, the gains are on the parts with figures, where most of their answers had been cut off. Gemma gained on the parts without figures instead:

| Model | All parts, v2 → harness 1 | Difference (95% interval) | Without figures | With figures |
|---|---|---|---|---|
| Kimi K2.7 | 40.4% → 74.2% | +33.8 (26.1 to 40.4) | 85.6% → 89.8% | 29.2% → 70.3% |
| GLM-5.3 Flash | 54.8% → 71.0% | +16.2 (9.8 to 23.3) | 89.1% → 89.6% | 46.2% → 66.3% |
| DeepSeek V4.1 Flash | 67.3% → 77.5% | +10.2 (4.6 to 15.8) | 94.0% → 94.0% | 60.5% → 73.3% |
| Gemma 4 31B | 28.7% → 32.7% | +3.9 (2.0 to 6.7) | 36.8% → 50.1% | 26.7% → 28.3% |
| Qwen 3.6 35B | 64.3% → 64.5% | +0.3 (0.0 to 0.8) | 87.5% → 87.5% | 58.5% → 58.8% |
| Apertus v1.5 70B | 16.3% → 16.5% | +0.2 (−0.1 to 0.5) | 50.4% → 50.1% | 7.8% → 8.1% |

The difference is in points of the score, with a paired bootstrap interval over the problems: before and after are drawn on the same problems, so the interval only reflects the answers that changed. It does not cover the variation between runs or of the grader. Over all parts the scores now come in a different order, with Kimi behind DeepSeek and ahead of GLM and Qwen, but the intervals of DeepSeek (72–83%), Kimi (68–80%) and GLM (60–81%) overlap, so the benchmark does not separate these three. Gemma rises from 37% to 50%, level with Apertus 70B: in v2 the server had answered Gemma slowly, especially in run 2, and many of its answers had been cut off at 290 seconds.

![Where the gain of each model comes from](../../results/figures/harness-1/gain.png)

The second chart splits each model's gain by the group of the answers that produced it. Summed over the six models, 29.1% of the gain came from answers that finished in the first request within v2's limit. These answers do not come from the tool, and they make up the whole gain of Gemma. The longer limit on RCP brought another 10.6%, mostly to DeepSeek, whose answers finished in the first request in 33 of 40 cases. The answers that went through the continuation brought the remaining 60.3%: 39.7% from answers that finished after it and 20.6% from answers that were cut off again but had written enough to earn points, almost all of them Kimi's. Counting only these, Kimi gained 28 points and GLM 9; GLM's continuations only started after 880 seconds, so its share measures the longer limit and the continuation together. Since every answer asked again is a new sample, some of these answers might also have gone faster in a plain repeat, so 60% is an upper bound for the continuation.

## Limits

Only the answers cut off in v2 were asked again. A new answer is a new sample, not the old one continued, so a part where the model happened to be slow in v2 gets a second chance that a fast answer never gets; on these parts the score is in effect the better of two tries. We did not measure how much this adds. The split of the gain separates the most visible part of it, the answers that now finished within v2's limit, but the answers that finished after the continuation also depend on how fast the server was and how long the new answer reasoned. The run was made at night, when the servers were less busy than during v2, which was made in the afternoon and evening.

Each answer was asked again once, so the scores with harness 1 have the run-to-run variation of a single run on these parts. Kimi's 90 answers that were cut off again are graded on an incomplete text. The answers that kept their v2 grade were graded under the grader's old name and those asked again under the new one, which agreed on 29 of 30 answers without figures and 24 of 30 with figures. The problems are still unreviewed drafts, as in v2.

GLM did not switch its thinking off in the continuation, and 51 of its 126 answers asked again were cut off at the token limit, which this tool does not address. The suspected limit of about 15 minutes on RCP did not appear in this run: every GLM request that ended without text stopped at our own limit of 880 seconds. One request ran to 934 seconds, because the time limit is checked when a piece of the reply arrives and the server paused for about a minute before the next one.

## Next steps

Harness 1 stays switched on for the next tools, with the limits above: `conclude` just under the server's limit on CSCS, and 880 seconds on RCP. To iterate faster, as our supervisor suggested, the next harnesses are evaluated on three models of different origins: Apertus v1.5 70B (Swiss AI), Gemma 4 31B (Google) and Qwen 3.6 35B (Alibaba). DeepSeek is left out because it is also the grader, and Kimi and GLM because their requests take long. These three models lost few points to the time limit and many to wrong answers, so the next tools have to make the answers more correct rather than finish them. For the models left out, a second continuation for Kimi (`--continuations 2`) and a larger token budget for GLM remain open.

## Reproduce

```bash
caffeinate -is zsh runs/2026-11-11_continuation_pilot.sh      # the pilot (Kimi think and conclude at 300 s, GLM, DeepSeek)
caffeinate -is zsh runs/2026-11-11_continuation_retry.sh      # takes up the pilot's requests that the server ended
caffeinate -is zsh runs/2026-11-12_conclude_590.sh            # Kimi conclude at 590 s
uv run python runs/2026-11-11_continuation_parts.py           # the pilot answer by answer against v2
uv run python runs/2026-11-12_grader_1017_check.py compare    # the grader under its new name against v2
caffeinate -is zsh runs/2026-11-12_harness_cutoffs.sh         # the run on the benchmark
zsh runs/2026-11-14_harness1_before.sh                        # v2's answers that were asked again, graded under the new name
uv run python runs/2026-11-14_harness1_compare.py --charts docs/figures/harness-1   # before and after, and the charts
```

The pilot scripts name DeepSeek V4.1 Flash as the grader; after the server renamed it, DeepSeek's answers and all the grades of the pilot were made under the name DeepSeek-V4.1-Flash-1017 with the same commands. Everything is written to `results/harness-1/` (`pilot/`, `grader-check/`, `full/`, `before/` and `compare/`), which git ignores.
