# Strategy: bare

**Status:** built ([`harnesses/bare.py`](../../../harnesses/bare.py)) · version 1 · `--harness bare`, the default

One request per part, exactly as in baseline v2:

- **System message:** `SOLVE_SYSTEM` from [`prompts.py`](../../../prompts.py): answer as a strong student would during the exam, show the main steps, state the final result clearly, write mathematics in LaTeX.
- **User message:** the question's figures first (with `--images`), a line saying what they are, then the exam's instructions, the problem's introduction and the question with its ID and points.
- **Answer:** the model's reply, without any `<think>` block.

Without modifiers, it sends the same request as v2, and a test checks this, so its answers can be compared with v2's. It is the reference that every other harness is measured against, on the same parts, models and runs.

With the [sandbox](../tools/sandbox.md), the one agent can also run code and hand in figures.

**Limits:** the model sees each part on its own, without its own answers to the earlier parts of the problem, and without the sandbox it can only answer in text, so a drawing has to be described in words. An answer cut off during the reasoning is empty.
