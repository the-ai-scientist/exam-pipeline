# Strategy: correct (proposal and corrector)

**Status:** built ([`harnesses/correct.py`](../../../harnesses/correct.py)) · version 1 · `--harness correct` · works with the [sandbox](../tools/sandbox.md) and with any modifier · never with [judge](judge.md)

Two agents, both the model under test, each with the budget of one bare answer:

1. **Proposer:** answers the part as the bare strategy does.
2. **Corrector:** receives the question, its figures and the proposal's text and figures (not the proposer's reasoning), checks every step and result, and writes the complete answer it would hand in (`CORRECT_REQUEST` in [`prompts.py`](../../../prompts.py)). That answer is graded.

If the corrector writes nothing, because its reply was cut off before any text, the proposal is handed in; the answer file's `submitted_by` says which agent wrote the graded answer. With the sandbox, both share the same one, so the corrector can rerun or extend the proposer's code and see its plots.

**What to measure:** the score against the bare strategy alone, how often the corrector changed the answer and whether for the better, and the cost: two requests or more per answer (the answer file's `agents` gives each agent's requests, tokens and seconds).
