# Strategy: correct (proposal and corrector)

**Status:** planned, not built · `--harness correct` once built · works with the [sandbox](../tools/sandbox.md) and with any modifier · never with [judge](judge.md)

Two agents, both the model under test:

1. **Proposer:** answers the part as the bare strategy does.
2. **Corrector:** receives the question and the proposal, checks every step and the final result against the question, and writes the corrected final answer, which is what the grader sees.

With the sandbox, both share the same one, so the corrector can rerun or extend the proposer's calculations and see its plots.

**What to measure:** the score against the bare strategy alone, the share of answers the corrector changed, and how often a change made it better or worse. It takes two requests per answer, inside the same budget of tokens and time.

**Open questions:** whether the corrector sees the proposer's reasoning or only its answer, and what happens when the budget runs out before the corrector has written (most likely: the proposal is submitted as it is).
