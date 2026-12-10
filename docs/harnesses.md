# Harnesses

A harness is how a model under test answers a part: what it is sent, how many requests it makes and which of its replies is handed in. The simplest, used in the baselines, is a single request per part (`bare`). The second half of the project added components around it and measured what each one changes. This page describes how each component works; the results are in [results/](results/).

| Component | What it does | Option of `solve` | Measured in |
|---|---|---|---|
| Continuation (`continue`) | continues a request cut off at the time limit with the model's own reasoning so far | `--continuations 1` | [continuation](results/continuation.md), and in every later experiment |
| Corrector (`correct`) | a second agent checks the first answer and writes the one handed in | `--harness correct` | [corrector](results/corrector.md), [combined](results/combined.md) |
| Course excerpts (`rag-<name>`) | adds five passages of the course's material, found for each part beforehand, to every request | `--rag passages.json` | [rag](results/rag.md), [combined](results/combined.md) |
| Concise note (`concise`) | asks the model in its system message to reason only as far as needed | `--concise` | [baseline v3](results/baseline.md#baseline-v3-the-concise-note) |
| Judge (`judge`) | three answers and a judge that picks and corrects the best one | `--harness judge` | built, tried on three parts only |
| Sandbox (`sandbox`) | lets every agent run Python, for calculations and plots | `--sandbox` | built, tried on three parts only |

A harness combines one strategy (`bare`, `correct` or `judge`) with any of the other components, and is named after them, such as `bare+continue` or `correct+continue+rag-courses`. Its answers go into a folder of their own, so that a report never mixes two harnesses.

## The bare strategy

One request per part, as shown in [how-it-works.md](how-it-works.md#3-solve-the-model-answers): a system message that asks the model to answer as a strong student would during the exam, and a user message with the question's figures, the exam's instructions, the problem's introduction and the question. Without any other part, it sends exactly the requests of baseline v2, which a test checks. Every other harness is compared with it on the same parts and models.

## The continuation

On the hardest parts, the reasoning models were often still reasoning when the time limit stopped them, and their answer was empty. In baseline v2, 339 of the 4,108 answers were empty, and 336 of them for this reason ([failure modes](results/failure-modes.md)). The time limit comes from the servers and depends on their load, so it is not something the benchmark should measure.

When a request is cut off at the time limit, the continuation sends the question again, followed by what the model had done so far:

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

Thinking is switched off where the server allows it. The reasoning goes into the user message rather than into an earlier assistant turn, because the chat templates of reasoning models drop the reasoning of earlier turns. A continuation has a budget of its own, that of one answer, and only the time limit starts one, since continuing an answer stopped at the token limit would only raise the token budget. In a pilot on 15 parts that Kimi K2.7 had left empty, asking for the answer at once (mode `conclude`) earned 71% of the points, while letting it reason further first (mode `think`) earned 43%, because half of those continuations were cut off again. Every later run uses one continuation in mode `conclude`.

## The corrector

The correct strategy has two agents, both the model under test, each with the budget of one answer. The proposer answers the part as the bare strategy does. The corrector then receives the question and its figures again, the proposal's text without its reasoning, and the instruction quoted in [how-it-works.md](how-it-works.md#4-a-harness-changes-the-requests): to check the proposal as an examiner would, recompute its key results and write the complete answer it would hand in. That answer is graded.

The proposal is handed in instead when the corrector's answer cannot be used: when it is empty, cut off at the time limit, or degenerates into repeating a phrase. A proposal without any text is never handed in instead of a correction that has some. The answer file's `submitted_by` says which agent wrote the graded answer.

**Proposals from an earlier run.** With `solve --harness correct --proposals <results folder>`, the proposer does not ask the model again but replays the bare answer of the same model, run and part from that folder, with its continuation, and only the corrector is sent. The corrected answer is then paired with the exact answer it corrects, so a comparison measures the corrector alone, without the noise of a second first answer, at half the requests. The replayed requests count their recorded seconds and tokens, so the corrector has the same budget as in a normal run. The [combined](results/combined.md) experiment uses this on the answers of the RAG run.

## Course excerpts (RAG)

Students prepare for these exams with the course's material, while the models see only the question. With the excerpts, every request of a part also contains five passages of the course's material, found beforehand by searching that material for the part's question. They come after the question's figures and before its text:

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

Every agent gets them in every request, the corrector and a continuation included. The models never search themselves: the search runs once before the run, so every run gives a part the same excerpts.

**The corpus.** The material comes from baugis, the collection of study material that students of D-BAUG share, and from one course page: 230 documents for the ten courses, roughly 130 students' summaries and notes, 86 exercise sheets or their solutions, and 16 lectures, lecture slides or aid sheets. They are not ours to publish, so the corpus stays outside the repository. [`runs/2026-11-27_rag_corpus.py`](../runs/2026-11-27_rag_corpus.py) left out scans, past exams and every document that contains a question of the benchmark or the solutions of three or more of its parts. Eight documents that contain part of the solution of one or two parts were kept, because these solutions are definitions taught in the lecture, which a student would also have in their notes.

**The search** ([`retrieval.py`](../retrieval.py)) splits each document into passages of about 1,000 characters and ranks the passages of the part's own course four ways: by word matching (BM25) and by the similarity of multilingual embeddings (`BAAI/bge-m3`, run locally), each with the question alone and with the question after the problem's introduction. The four rankings are fused by reciprocal rank fusion, and the best five passages are kept, at most two from one downloaded file. Without that cap, one long summary supplied 62% of the excerpts of the two Baustatik exams.

**What it misses.** Tables, formulas and scanned pages are lost when the PDFs are turned into text, and the search reads only the question's text, not its figures. Exercise sheets are worded like exam questions, so the search often returns other exercises' statements rather than their solutions. The introduction calls every excerpt a student's summary, although many come from exercise sheets and lectures.

## The concise note

The concise modifier adds a paragraph to the system message of every request:

> Your time for this question is limited: an answer still unfinished after a few minutes is lost, and only your final answer is graded. Work efficiently. Reason only as far as the question needs, check each intermediate result once, do not re-derive results you already have, and do not try other methods once one works. Write your final answer as soon as you are confident in it.

It was meant to prevent the empty answers that the time limit causes. In baseline v3 it made the answers a fifth to a third shorter but did not make the time-outs rarer, so the later experiments use the continuation instead ([results/baseline.md](results/baseline.md#baseline-v3-the-concise-note)).

## Built but not measured: the judge and the sandbox

**The judge strategy** has three agents answer the part independently, then a fourth, the judge, receives the three answers without their reasoning, works out the step where they disagree and writes the answer handed in. It takes about four times as long as one answer.

**The sandbox** lets every agent run Python by ending a message with a code block. The block runs in a Docker container without network (60 seconds, 2 GB of memory, at most 8 runs per agent), and the next message gives back what it printed and up to four images it saved. It has numpy, scipy, sympy, matplotlib, pandas, Pillow and OpenCV, and on purpose no engineering solvers, which would do the work for the model. A final answer can hand in the plots it saved as figures, which the grader then sees.

Both were tried on three parts in November (`runs/2026-11-22_multiagent-debug.sh`), which led to the fallback rules of the corrector, but neither was run on the benchmark. The sandbox is described in full in [reference/sandbox.md](reference/sandbox.md).

## How a harness is built

The code is in [`harnesses/`](../harnesses/), one file per component. For each answer, `solve` gives the harness a `Session`, through which every request goes. The session applies the modifiers and the excerpts, gives each request what is left of its agent's budget, continues a request cut off at the time limit, and records every request in the answer's trace. A strategy only decides which requests to send and which reply to hand in, and it sees what a student sees, never the solution. Each component has a version, recorded in the answer file, and a component's version changes whenever what it sends changes.

```sh
uv run python pipeline.py solve <exams> --models <models> --images --continuations 1 --harness correct
                    # answers into <model>~correct+continue-images/
uv run python pipeline.py solve <exams> --models <models> --images --continuations 1 --rag passages.json
                    # answers into <model>~bare+continue+rag-<name>-images/
uv run python pipeline.py grade <exams> --model <grader> --images       # grades every harness's answers
uv run python pipeline.py report <exams> --continuations 1 --harness correct   # one report per harness
```

How the code fits together, how to add a component and how to build the excerpts are in [reference/harness-code.md](reference/harness-code.md).
