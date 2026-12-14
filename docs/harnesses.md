# Harnesses

A harness determines how a model under test answers a question: what it is sent, how many requests it makes and which of its replies becomes the final answer. The simplest, used in the baselines, is a single request per question (`bare`). The second half of the project added inference-time components around it and measured what each one changes. This page describes how each component works; the results pages are listed in [benchmark.md](benchmark.md#benchmark-versions-and-experiments).

| Component | What it does | Option of `solve` | Measured in |
|---|---|---|---|
| Timeout continuation (`continue`) | continues a timed-out request with the model's own reasoning so far | `--continuations 1` | [continuation](results/continuation.md), and in every experiment from 27 November |
| Corrector (`correct`) | a second request to the same model checks the first answer and writes the final answer | `--harness correct` | [corrector](results/corrector.md), [combined](results/combined.md) |
| Retrieval-augmented generation (`rag-courses` in our runs) | adds five passages of the course material, retrieved for each question beforehand, to every request | `--rag passages.json` | [rag](results/rag.md), [combined](results/combined.md) |
| Concise note (`concise`) | asks the model in its system message to reason only as far as needed | `--concise` | [concise-prompt experiment (v3)](results/baseline.md#the-concise-prompt-experiment-v3) |
| Judge (`judge`) | three answers and a judge that picks and corrects the best one | `--harness judge` | implemented; did not improve the answers in first tests |
| Sandbox (`sandbox`) | lets every agent run Python, for calculations and plots | `--sandbox` | implemented; did not improve the answers in first tests |

A configuration combines one strategy (`bare`, `correct` or `judge`) with any of the other components, and is named after them, such as `bare+continue` or `correct+continue+rag-courses`. RAG's part of the name is the one given to `retrieval.py --name`. Its answers go into a folder of their own, so that a report never mixes two configurations.

## The bare strategy

One request per question, as shown in [how-it-works.md](how-it-works.md#3-solve-the-model-answers): a system message that asks the model to answer as a strong student would during the exam, and a user message with the question's figures, the exam's instructions, the problem's introduction and the question. Without any other component, it sends exactly the requests of baseline v2, which a test checks. The other configurations are compared with it, or from 27 November on with it plus the continuation (`bare+continue`), on the same questions and models.

## The timeout continuation

On the hardest questions, the reasoning models were often still reasoning when they reached the time limit, and their answer was empty. In baseline v2, 339 of the 4,108 answers were empty, and 336 of them because the request timed out before the model had written any answer text ([failure modes](results/failure-modes.md)). The time limit itself is fixed, but whether a model reaches it depends both on how long it reasons and on the server's throughput, which changes with its load ([benchmark.md](benchmark.md#inference-constraints)). The continuation reduces the impact of this server-side constraint.

When a request times out, the continuation sends the question again, followed by what the model had done so far:

```text
<the question, as in the first request>

You already worked on this question, but your work was stopped by the time limit. This is your own reasoning so far:
<previous_reasoning>
<the reasoning of the cut-off request>
</previous_reasoning>

You had begun your answer:                            (only if it had)
<previous_answer>
<the text it had written>
</previous_answer>

Do not reason any further. Using the work above, write your complete final answer to the question now: show the
main steps and state the final result clearly.
```

Where the server allows it, the model's thinking mode is switched off for this request, so that it writes the answer at once. The earlier reasoning is pasted into the user message, as shown above, because the chat templates of reasoning models delete the reasoning of earlier assistant messages before the model reads them. A continuation has a budget of its own, that of one request, and only a timeout starts one, since continuing an answer stopped at the token limit would only raise the token budget. It therefore needs a time limit (`--time-limit`). Without one, the continuation never starts.

The text above is the default mode, `conclude`. With `--continue-mode think`, the model instead keeps reasoning before it answers. In the pilot this left more answers unfinished, so every experiment used `conclude`.

## The corrector

The corrector addresses wrong answers rather than missing ones. The correct strategy has two agents, both the model under test, each with the budget of one request. The proposer answers the question as the bare strategy does. The corrector then receives the question and its figures again, the proposal's text without its reasoning, and the instruction quoted in [how-it-works.md](how-it-works.md#4-how-the-harness-changes-the-solvers-requests): to check the proposal as an examiner would, recompute its key results and write the complete answer it would hand in. That answer is the final answer.

The proposal becomes the final answer instead when the corrector's answer cannot be used: when it is empty, timed out, or degenerates into repeating a phrase. A proposal without any text never replaces a correction that has some. The answer file's `submitted_by` records which agent wrote the final answer.

**Proposals from an earlier run.** With `solve --harness correct --proposals <results folder>`, the proposer is not asked again. Its requests, including any continuation, are taken from the answer saved in that folder for the same model, run and question, given with the same settings but without the corrector. Only the corrector sends new requests, with its own continuation if it times out. Each corrected answer is therefore compared with the exact first answer it corrects, so the comparison is not affected by how much a model's first answer varies between runs. The [combined](results/combined.md) experiment uses this on the saved answers of the RAG experiment.

## Retrieval-augmented generation (RAG)

Students prepare for these exams with the course material, while the models see only the question. With RAG, every request for a question also contains five passages of the course material, retrieved beforehand by searching that material with the question. The passages come after the question's figures and before its text, introduced as follows (the prompt calls them excerpts):

```text
Excerpts from students' summaries of this course, found by searching them for this question. They may contain errors
or not apply to this question; use what helps.

<excerpts>
[1] <file name>, page <n>:
<a passage of about 1,000 characters>

[2] …
</excerpts>

<the question, as in the bare strategy>
```

Every agent receives them in every request, the corrector and a continuation included. The models never search themselves: retrieval runs once before the experiment, so every run gives a question the same passages.

**The corpus.** The material comes from baugis, the collection of study material that students of D-BAUG share: 230 documents for the ten courses, roughly 130 students' summaries and notes, 86 exercise sheets or their solutions, and 16 lectures, lecture slides or aid sheets. They are not ours to publish, so the corpus stays outside the repository.

**Retrieval** ([`retrieval.py`](../retrieval.py)) searches only the material of the question's own course, by matching words and by comparing multilingual embeddings, and keeps the five best passages; [reference/harness-code.md](reference/harness-code.md#building-the-rag-passages) describes how.

## The concise note

The concise modifier adds a paragraph to the system message of every request:

> Your time for this question is limited: an answer still unfinished after a few minutes is lost, and only your final answer is graded. Work efficiently. Reason only as far as the question needs, check each intermediate result once, do not re-derive results you already have, and do not try other methods once one works. Write your final answer as soon as you are confident in it.

It was meant to prevent the empty answers caused by timeouts. In the concise-prompt experiment (v3) the answers were a fifth to a third shorter than in v2, but timeouts were not rarer, so the later experiments handle timeouts with the continuation.

## Implemented but not pursued: the judge and the sandbox

**The judge strategy** has three agents answer the question independently. A fourth, the judge, then receives the three answers without their reasoning, works out the step where they disagree and writes the final answer. If the judge's answer is unusable, the first usable of the three answers is handed in. It takes about four times as long as one answer.

**The sandbox** lets every agent run Python by ending a message with a code block, which runs in a container, without network in the default Docker backend; the next message gives back what it printed and the images it saved, and a final answer can include those plots as figures. [reference/sandbox.md](reference/sandbox.md) lists its packages and limits.

Neither improved the answers in these first tests, so we did not evaluate them on the benchmark.

## How a harness is built

The code is in [`harnesses/`](../harnesses/), one file per component. For each answer, `solve` gives the harness a `Session`, through which every request goes. The session applies the modifiers and the RAG passages, gives each request what is left of its agent's budget, continues a timed-out request, and records every request in the answer's trace. A strategy only decides which requests to send and which reply becomes the final answer, and it sees what a student sees, never the solution. Each component has a version, recorded in the answer file, and a component's version changes whenever what it sends changes.

```sh
# answers into <model>~correct+continue-images/
uv run python pipeline.py solve <exams> --models <models> --images \
  --max-tokens 48000 --time-limit 590 --continuations 1 --harness correct
# answers into <model>~bare+continue+<name>-images/
uv run python pipeline.py solve <exams> --models <models> --images \
  --max-tokens 48000 --time-limit 590 --continuations 1 --rag passages.json
# grades the answers of every configuration
uv run python pipeline.py grade <exams> --model <grader> --images
# one report per configuration
uv run python pipeline.py report <exams> --continuations 1 --harness correct
```

How the code fits together, how to add a component and how to build the RAG passages are in [reference/harness-code.md](reference/harness-code.md).
