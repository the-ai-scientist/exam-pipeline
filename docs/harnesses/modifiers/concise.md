# Modifier: concise

**Status:** built ([`harnesses/concise.py`](../../../harnesses/concise.py)) · version 1 · `--concise`, with any strategy

Adds `CONCISE_NOTE` from [`prompts.py`](../../../prompts.py) to the end of the system message of every request, so with a strategy of several agents, every agent's:

> Your time for this question is limited: an answer still unfinished after a few minutes is lost, and only your final answer is graded. Work efficiently. Reason only as far as the question needs, check each intermediate result once, do not re-derive results you already have, and do not try other methods once one works. Write your final answer as soon as you are confident in it.

**Why:** in v2, 431 answers were cut off, almost all at the time limit, and 339 of them were empty because the model was still reasoning ([failure modes](../../results/failure-modes.md)). The models do not know that an answer has a time limit, nor how fast their server is.

**What to measure**, against the bare strategy alone on the same parts and at the same time:

- the share of answers cut off and left empty;
- the tokens and seconds per answer, and the length of the reasoning, which the trace now keeps;
- the score on the written answers, since reasoning less can mean answering worse.

**Expected:** reasoning models are trained to reason as long as they judge necessary, and an instruction often shortens the visible answer more than the reasoning. The note is untested; if it works, it should work best on models that re-check at length, such as DeepSeek V4.1 Flash. A model cannot see the clock, so the note can only ask it to hurry, not tell it how much time is left.
