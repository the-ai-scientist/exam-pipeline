# Strategy: judge (several answers and a judge)

**Status:** built ([`harnesses/judge.py`](../../../harnesses/judge.py)) · version 1 · `--harness judge` · works with the [sandbox](../tools/sandbox.md) and with any modifier · never with [correct](correct.md)

Four agents, all the model under test, each with the budget of one bare answer:

1. **Three answerers:** each answers the part independently, as the bare strategy does, one after the other.
2. **Judge:** receives the question, its figures and the three answers' texts and figures (not their reasoning), picks the most likely correct one, checks and corrects it, and writes the complete answer it would hand in (`JUDGE_REQUEST` in [`prompts.py`](../../../prompts.py)). That answer is graded.

An empty answer is shown to the judge as empty. If the judge writes nothing, the first answer with any text is handed in, and `submitted_by` names it. With the sandbox, all four share the same one, so the judge can check a result by running the answerers' code again.

**What to measure:** the score against the bare strategy alone and against [correct](correct.md), how often the three answers disagree, and the cost: four requests or more per answer. The answerers run one after the other, so one answer can take four times as long as a bare one; `--parallel` still runs several parts at the same time.
