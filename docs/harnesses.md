# Harnesses

A harness determines how a model under test answers a question: what it is sent, how many requests it makes and which of its replies becomes the final answer. The simplest, used in the baselines, is a single request per question (`bare`). The second half of the project added inference-time components around it and measured what each one changes. This page describes how each component works; the results are in [results/](results/).

| Component | What it does | Option of `solve` | Measured in |
|---|---|---|---|
| Timeout continuation (`continue`) | continues a timed-out request with the model's own reasoning so far | `--continuations 1` | [continuation](results/continuation.md), and in every later experiment |
| Corrector (`correct`) | a second request to the same model checks the first answer and writes the final answer | `--harness correct` | [corrector](results/corrector.md), [combined](results/combined.md) |
| Retrieval-augmented generation (`rag-<name>`) | adds five passages of the course material, retrieved for each question beforehand, to every request | `--rag passages.json` | [rag](results/rag.md), [combined](results/combined.md) |
| Concise note (`concise`) | asks the model in its system message to reason only as far as needed | `--concise` | [concise-prompt experiment (v3)](results/baseline.md#the-concise-prompt-experiment-v3) |
| Judge (`judge`) | three answers and a judge that picks and corrects the best one | `--harness judge` | implemented; did not improve the answers in first tests |
| Sandbox (`sandbox`) | lets every agent run Python, for calculations and plots | `--sandbox` | implemented; did not improve the answers in first tests |

A configuration combines one strategy (`bare`, `correct` or `judge`) with any of the other components, and is named after them, such as `bare+continue` or `correct+continue+rag-courses`. Its answers go into a folder of their own, so that a report never mixes two configurations.

## The bare strategy

One request per question, as shown in [how-it-works.md](how-it-works.md#3-solve-the-model-answers): a system message that asks the model to answer as a strong student would during the exam, and a user message with the question's figures, the exam's instructions, the problem's introduction and the question. Without any other component, it sends exactly the requests of baseline v2, which a test checks. Every other configuration is compared with it on the same questions and models.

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

Thinking is switched off where the server allows it. The reasoning goes into the user message rather than into an earlier assistant turn, because the chat templates of reasoning models drop the reasoning of earlier turns. A continuation has a budget of its own, that of one request, and only a timeout starts one, since continuing an answer stopped at the token limit would only raise the token budget. In a pilot on 15 questions that Kimi K2.7 had left empty, asking for the answer at once (mode `conclude`) earned 71% of the points, while letting it reason further first (mode `think`) earned 43%, mainly because half of the `think` continuations timed out again ([`runs/2026-11-11_continuation_pilot.sh`](../runs/2026-11-11_continuation_pilot.sh)). Every later run uses one continuation in mode `conclude`.

## The corrector

The corrector addresses wrong answers rather than missing ones. The correct strategy has two agents, both the model under test, each with the budget of one request. The proposer answers the question as the bare strategy does. The corrector then receives the question and its figures again, the proposal's text without its reasoning, and the instruction quoted in [how-it-works.md](how-it-works.md#4-a-harness-changes-the-requests): to check the proposal as an examiner would, recompute its key results and write the complete answer it would hand in. That answer is the final answer.

The proposal becomes the final answer instead when the corrector's answer cannot be used: when it is empty, timed out, or degenerates into repeating a phrase. A proposal without any text never replaces a correction that has some. The answer file's `submitted_by` records which agent wrote the final answer.

**Proposals from an earlier run.** With `solve --harness correct --proposals <results folder>`, the proposer does not query the model again but replays the saved `bare` answer of the same model, run and question from that folder, with its continuation, and only the corrector is queried. The corrected answer is then paired with the exact initial response it corrects, so the comparison controls for the variability of the first inference request. The saved proposer requests are replayed, including any continuation, and only the corrector makes live requests, with its own continuation if it times out. The replayed requests count their recorded seconds and tokens, so the corrector has the same budget as in a normal run. The [combined](results/combined.md) experiment uses this on the saved answers of the RAG experiment.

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

**The corpus.** The material comes from baugis, the collection of study material that students of D-BAUG share, and from one course page: 230 documents for the ten courses, roughly 130 students' summaries and notes, 86 exercise sheets or their solutions, and 16 lectures, lecture slides or aid sheets. They are not ours to publish, so the corpus stays outside the repository. [`runs/2026-11-27_rag_corpus.py`](../runs/2026-11-27_rag_corpus.py) left out scans, past exams and every document that contains a question of the benchmark or the solutions of three or more of its questions. Eight documents that contain part of the solution of one or two questions were kept, because these solutions are definitions taught in the lecture, which a student would also have in their notes ([results/rag.md](results/rag.md#three-questions-whose-answer-is-in-the-material) measures their effect).

**Retrieval** ([`retrieval.py`](../retrieval.py)) splits each document into passages of about 1,000 characters and ranks the passages of the question's own course four ways: by lexical matching (BM25) and by the cosine similarity of multilingual embeddings (`BAAI/bge-m3`, run locally), each with the question alone and with the question after the problem's introduction. The four rankings are combined by reciprocal rank fusion, and the top five passages are kept, at most two from one downloaded file. Without that cap, one long summary supplied 62% of the passages for the two Structural Analysis exams.

**What it misses.** Tables, formulas and scanned pages are lost when the PDFs are converted to text, and retrieval uses only the question's text, not its figures. Exercise sheets are worded like exam questions, so retrieval often returns the statements of other exercises rather than their solutions. The prompt calls every passage an excerpt from students' summaries, although many come from exercise sheets and lectures.

## The concise note

The concise modifier adds a paragraph to the system message of every request:

> Your time for this question is limited: an answer still unfinished after a few minutes is lost, and only your final answer is graded. Work efficiently. Reason only as far as the question needs, check each intermediate result once, do not re-derive results you already have, and do not try other methods once one works. Write your final answer as soon as you are confident in it.

It was meant to prevent the empty answers caused by timeouts. In the concise-prompt experiment (v3) the answers were a fifth to a third shorter than in v2, but timeouts were not rarer, so the later experiments handle timeouts with the continuation. Since v3 also changed the grader version and ran on another night, this is not a controlled measurement of the note ([results/baseline.md](results/baseline.md#the-concise-prompt-experiment-v3)).

## Implemented but not pursued: the judge and the sandbox

**The judge strategy** has three agents answer the question independently. A fourth, the judge, then receives the three answers without their reasoning, works out the step where they disagree and writes the final answer. It takes about four times as long as one answer.

**The sandbox** lets every agent run Python by ending a message with a code block. The block runs in a Docker container without network (60 seconds, 2 GB of memory, at most 8 runs per agent), and the next message gives back what it printed and up to four images it saved. It has numpy, scipy, sympy, matplotlib, pandas, Pillow and OpenCV, and on purpose no engineering solvers, which would do the work for the model. A final answer can include the plots it saved as figures, which the grader then sees.

Théo tested both in November (`runs/2026-11-22_multiagent-debug.sh`). Neither improved the answers in these first tests, so we did not evaluate them on the benchmark, but the tests led to the fallback rules of the corrector. The sandbox is described in full in [reference/sandbox.md](reference/sandbox.md).

## How a harness is built

The code is in [`harnesses/`](../harnesses/), one file per component. For each answer, `solve` gives the harness a `Session`, through which every request goes. The session applies the modifiers and the RAG passages, gives each request what is left of its agent's budget, continues a timed-out request, and records every request in the answer's trace. A strategy only decides which requests to send and which reply becomes the final answer, and it sees what a student sees, never the solution. Each component has a version, recorded in the answer file, and a component's version changes whenever what it sends changes.

```sh
uv run python pipeline.py solve <exams> --models <models> --images --time-limit 590 --continuations 1 --harness correct
                    # answers into <model>~correct+continue-images/
uv run python pipeline.py solve <exams> --models <models> --images --time-limit 590 --continuations 1 --rag passages.json
                    # answers into <model>~bare+continue+rag-<name>-images/
uv run python pipeline.py grade <exams> --model <grader> --images       # grades the answers of every configuration
uv run python pipeline.py report <exams> --continuations 1 --harness correct   # one report per configuration
```

How the code fits together, how to add a component and how to build the RAG passages are in [reference/harness-code.md](reference/harness-code.md).
