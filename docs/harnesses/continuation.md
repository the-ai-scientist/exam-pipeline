# Continuation (harness 1)

**Status:** built ([`harnesses/continuation.py`](../../harnesses/continuation.py)) · version 1, prompt 2026-11-11.1 · `--continuations 1`, with any strategy, the sandbox and any modifier · measured as [harness 1](../results/harness-1.md)

When a request of any agent is cut off at the time limit, the agent sends the request again with the model's own reasoning so far added after the question, together with the start of its answer if it had begun one (`continue_text` in [`prompts.py`](../../prompts.py)). In the default mode, `conclude`, the added text ends with

> Do not reason any further. Using the work above, write your complete final answer to the question now: show the main steps and state the final result clearly.

and thinking is switched off where the server allows it. The continuation's reply replaces the cut-off one. The reasoning goes into the user message rather than into an earlier assistant turn, because the chat templates of reasoning models drop the reasoning of earlier turns. Only the time limit starts a continuation: continuing an answer stopped at the token limit would only raise the token budget.

Each continuation has a budget of its own, that of a bare answer (`--max-tokens` and `--time-limit`), on top of the agent's. With less time, a model that writes its working into the answer is cut off again while it writes: in the pilot, a limit of 300 seconds cut off 8 of Kimi's 12 continued answers. `--continue-mode think` lets the model reason further before it answers, and `--continuations N` allows up to N continuations, each handed the reasoning and the written text of the request before it. In mode conclude a continuation reasons little, so a second one mostly receives what the first had written.

## With the strategies and the sandbox

**Correct and judge.** Every agent's cut-off request is continued, so the proposer's answer is finished before the corrector reads it, and a judge sees continued answers. The checks that decide whether a reviewer's answer can be handed in (`usable` in [`agent.py`](../../harnesses/agent.py)) look at how its continuation ended, not at the cut-off request. Since each continuation comes on top of the agent's budget, an agent can take up to twice the time of a bare answer, and the answer file's `agents` can show more seconds than `--time-limit`.

**The sandbox.** The agent's closing request takes the place of the continuation. When the agent's last request was cut off at the time limit, the closing request gets that request's reasoning and the budget of a bare answer instead of 2,000 tokens and 60 seconds. There is one such request whatever N is, and it always concludes, since the closing request asks for the final answer; `--continue-mode think` changes only the harness's name there. Without `--continuations`, the closing request is unchanged.

**Folders and reports.** The answers go into `<model>~<strategy>[+sandbox]+continue[+concise][-images]/`, such as `DeepSeek…~bare+continue+concise-images/`, and `report` needs the same `--continuations` and `--continue-mode` to find them. Other settings have names of their own (`continue-think`, `continue2`), so their answers never share a folder with those of `continue`. To compare with baseline v3, use v3's limits: `--time-limit 590` on RCP and 290 for Gemma and Apertus 70B on CSCS, with `--max-tokens 48000`.

**In the answer file**, each continuation is marked in the trace (`"continuation": 1`), and `first_finish_reason` gives how the first request of the agent that wrote the answer ended. Without the sandbox, an answer that was cut off and then finished therefore has `first_finish_reason` `time` and `finish_reason` `stop`; with the sandbox, the first request is the agent's first round of code. For the other agents of a strategy, the trace shows which requests were continued.

## Why

On CSCS the limit comes from the server, which ends a request after ten minutes (five for Gemma and Apertus 70B) and keeps nothing of it; on RCP, which runs DeepSeek and Qwen, the 590 seconds are our own limit. Either way, how long a model needs depends on how busy its server is. In v2, 431 answers were cut off and 339 were empty, 336 of them because the time limit came while the model was still reasoning ([failure modes](../results/failure-modes.md)). Asking the models to work faster does not prevent this on the hardest parts: with the concise note, DeepSeek was cut off 43 and 36 times in the two runs of v3, against 31 and 9 in v2 ([benchmark-v3](../results/benchmark-v3.md)).

## What it changed

In a pilot on 15 parts that Kimi K2.7 had left empty in at least one run of v2, where it scored 6% and 17%, it scored 71% with one continuation in mode conclude and 43% in mode think, in which it reasoned further and 6 of its 12 continued answers were cut off again. On the night of 14 November, six of the eight models of v2 then answered every part with one continuation in mode conclude, and each answer was graded both on its first request alone and as continued, so both sides come from the same answers and the same server load ([harness 1](../results/harness-1.md)). On the 241 parts of v3, the scores of the four models of the harness work changed as follows:

| Model | Runs | First request alone | With the continuation | Difference (95% interval) |
|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 1 | 69.1% | 84.1% | +14.9 (+7.9 to +22.5) |
| Qwen 3.6 35B | 2 | 61.8% | 66.4% | +4.6 (+2.6 to +6.5) |
| Gemma 4 31B | 2 | 30.5% | 30.6% | +0.1 (−0.8 to +0.8) |
| Apertus v1.5 70B | 2 | 17.5% | 17.6% | +0.1 (−0.2 to +0.3) |

DeepSeek and Qwen reason before they answer, so their cut-off answers were mostly empty, and the continuation finished every one of them: 31 of DeepSeek's and 58 of Qwen's. Gemma and Apertus write their working into the answer, so a cut-off answer of theirs already held text that was graded; the continuation finished more of their answers but left their scores where they were. These answers were given with v2's prompt, without the concise note, on another night than v3, so only the differences carry over: the scores themselves cannot be set beside those of v3 or of the correct strategy.

## Cost and limits

- Each cut-off answer costs one more request, which can take as long as a bare answer. Answers that finish in time cost nothing more.
- A model that ignores the switch that turns thinking off reasons again in its continuation. GLM-5.3 Flash did so in all its continuations, and 19 of its answers stayed empty.
- A continuation can itself be cut off while it writes, and is then graded on what it wrote. This happened to 42 of Kimi's 84 continued answers.
- The continuation has not yet been measured together with concise or with the correct strategy, nor against the bare strategy on the same night as v3, and the sandbox's closing request with the handover has not yet run on real models.
