# Strategy: judge (several answers and a judge)

**Status:** planned, not built · `--harness judge` once built · works with the [sandbox](../tools/sandbox.md) and with any modifier · never with [correct](correct.md)

Several agents, all the model under test:

1. **Answerers:** two or three independent answers to the part, each as the bare strategy gives it.
2. **Judge:** receives the question and the answers, picks the best one, corrects it where needed, and submits the final answer, which is what the grader sees.

With the sandbox, all of them share the same one, so the judge can check a result by running the calculations again.

**What to measure:** the score against the bare strategy alone and against [correct](correct.md), how often the answers disagree, how often the judge picked the answer that the grader scores best, and the cost: three or four requests per answer, inside the same budget of tokens and time.

**Open questions:** whether the answers run one after the other or at the same time (faster, but each takes requests from the rate limit of 15 per minute), how the budget is split among them, and what the judge submits if the budget runs out before it has written.
