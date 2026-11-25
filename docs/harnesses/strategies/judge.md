# Strategy: judge (several answers and a judge)

**Status:** built ([`harnesses/judge.py`](../../../harnesses/judge.py)) · version 3 · `--harness judge` · works with the [sandbox](../tools/sandbox.md) and with any modifier · never with [correct](correct.md)

Four agents, all the model under test, each with the budget of one bare answer:

1. **Three answerers:** each answers the part independently, as the bare strategy does, one after the other.
2. **Judge:** receives the question, its figures and the three answers' texts and figures (not their reasoning), is told not to assume any of them is right, to work out itself the step where they disagree (a majority is evidence, not proof), and not to take a substitute value given for later parts as this part's answer (version 2). It builds on the best one, corrects it, and writes the complete answer it would hand in (`JUDGE_REQUEST` in [`prompts.py`](../../../prompts.py)). That answer is graded.

An empty answer is shown to the judge as empty. If the judge's answer cannot be used (nothing written, cut off at the time limit, or degenerated into repetition), the first usable answer is handed in, or else the first with any text, and `submitted_by` names it. When no answer has any text, the judge's own is handed in as written, even cut off, since it is graded on what it contains, as in the bare strategy (version 3; version 2 handed in an empty answer). With the sandbox, all four share the same one, so the judge can check a result by running the answerers' code again.

A candidate is shown to the reviewer without its reasoning and without the repetition it may have degenerated into, which would only spend the reviewer's budget; it is marked when it is empty, degenerate, or cut off at the time limit and so unfinished (version 2).

**What to measure:** the score against the bare strategy alone and against [correct](correct.md), how often the three answers disagree, and the cost: four requests or more per answer. The answerers run one after the other, so one answer can take four times as long as a bare one; `--parallel` still runs several parts at the same time.
