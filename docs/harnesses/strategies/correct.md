# Strategy: correct (proposal and corrector)

**Status:** built ([`harnesses/correct.py`](../../../harnesses/correct.py)) · version 3 · `--harness correct` · works with the [sandbox](../tools/sandbox.md) and with any modifier · never with [judge](judge.md)

Two agents, both the model under test, each with the budget of one bare answer:

1. **Proposer:** answers the part as the bare strategy does.
2. **Corrector:** receives the question, its figures and the proposal's text and figures (not the proposer's reasoning), is told not to assume it is right: to check that it answers the part asked and reads every given value correctly, to recompute the key results, and not to take a substitute value given for later parts as this part's answer. It then writes the complete answer it would hand in (`CORRECT_REQUEST` in [`prompts.py`](../../../prompts.py)). That answer is graded.

The proposal is handed in when the corrector's answer cannot be used: nothing written, its last reply cut off at the time limit, or its text degenerated into repetition (version 2; seen on the debug set, where a degenerate correction replaced a right proposal). A proposal without any text is never handed in instead of a correction that has some: the corrector then answered the question alone, and its answer, even cut off, is graded on what it contains, as in the bare strategy (version 3; version 2 handed in the empty proposal). The answer file's `submitted_by` says which agent wrote the graded answer. With the sandbox, both share the same one, so the corrector can rerun or extend the proposer's code and see its plots.

A candidate is shown to the reviewer without its reasoning and without the repetition it may have degenerated into, which would only spend the reviewer's budget; it is marked when it is empty, degenerate, or cut off at the time limit and so unfinished (version 2).

**Proposals from an earlier run:** the proposer sends the same requests as the bare strategy's one agent (`question_messages` in [`harnesses/agent.py`](../../../harnesses/agent.py)). `solve --proposals <results folder>` therefore takes each proposal from the bare answer of the same model, run and part in that folder, given with the same continuation, excerpts, modifiers and settings: the proposer replays its requests, its continuation included, and only the corrector is asked. Each answer is then paired with the bare answer it builds on, so that the comparison measures the corrector alone, without the noise of a second proposal, at half the requests. A part without such an answer fails rather than asking a new proposal, and the answer file's `proposal` names the bare answer and how many of its requests were replayed. Not with the sandbox, whose state cannot be replayed.

**What to measure:** the score against the bare strategy alone, how often the corrector changed the answer and whether for the better, and the cost: two requests or more per answer (the answer file's `agents` gives each agent's requests, tokens and seconds).
