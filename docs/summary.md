# Summary of the system

This repository benchmarks open language models on past ETH exams of D-BAUG: the models answer each part of an exam, a grader model scores each answer against the official solution, and the scores add up per model, exam and kind of question. The next step is the harness: giving the models ways to answer better, and measuring what each one changes.

## The whole pipeline

```mermaid
flowchart TD
    DB["<b>problemdb/data/{subject}/{exam}/</b><br/>11 exams, 278 gradable parts: questions, solutions,<br/>rubrics, figures (private dataset, ignored by Git)"]
    DB -->|"exams.py: validate, one item per part, filters"| Q["<b>question</b>: what a student sees<br/>instructions, context, prompt, points, question figures"]
    DB --> G["<b>grading</b><br/>solution, grading notes, rubric criteria<br/>with their allowed scores, solution figures"]
    Q --> H
    subgraph H["solve, through a harness (harnesses/)"]
        direction LR
        S["strategy<br/>bare | correct | judge"]
        T["tools<br/>sandbox"]
        CN["continuation<br/>continue"]
        RG["excerpts of course material<br/>rag-&lt;name&gt;"]
        M["modifiers<br/>concise"]
        SE["Session<br/>budget of each agent, trace, sandbox"]
    end
    H --> A["<b>answers/{model}[~{harness}][-images]/run{k}/{part}.json</b><br/>answer and its figures, finish reason, tokens, time,<br/>trace of every request with the reasoning, code runs"]
    A --> GR["grade: the grader scores each answer per rubric criterion<br/>JSON schema, each reply checked, up to three attempts"]
    G --> GR
    GR --> GF["<b>grades/{grader}[-images]/{model}[~{harness}][-images]/run{k}/{part}.json</b>"]
    GF -->|"report: one harness at a time, stale grades left out"| R["<b>_reports/{selection}[~{harness}]/</b><br/>items.csv, answers.csv, summary.csv, by_type.csv"]
    R -->|"analysis.py, graders.py, failures.py"| C["charts and tables<br/>copied into docs/results/figures/ by runs/rebuild_figures.sh"]
```

A model under test never receives the solution, the rubric or the grading notes, whatever the harness; a test plants marker words in them and checks that no request contains them. Every answer and grade records fingerprints of what its model saw, so a correction in the database shows which results it makes stale.

## The parts

| Part | Code | Docs |
|---|---|---|
| Question database | [`problemdb/`](../problemdb/README.md) | its README and `CONVENTIONS.md` |
| Reading the exams | `exams.py`, `exam_items.py` | [pipeline: choosing the items](system/pipeline.md#choosing-the-items) |
| Harnesses | [`harnesses/`](../harnesses/), prompts in `prompts.py` | [harnesses/](harnesses/README.md) |
| Answering, grading, reporting | `pipeline.py` (`solve`, `grade`, `report`) | [system/pipeline.md](system/pipeline.md) |
| Connection to the servers | `llm.py`: streaming, time limit, rate limit, the reasoning kept | [pipeline: requests and limits](system/pipeline.md#requests-and-limits) |
| Analysis | `analysis.py`, `graders.py`, `failures.py` | [system/pipeline.md](system/pipeline.md) |
| Experiments | `runs/`, one script per run | [runs/README.md](../runs/README.md) |
| Tests | `tests/`, with fake models on an invented exam | [pipeline: tests](system/pipeline.md#tests) |

## Models, servers and limits

- **Servers:** the Swiss AI server, with models run by CSCS (`CSCS-Inference/`) and by EPFL's RCP (`RCP-AIaaS/`). Only these may receive solutions, so only these may grade.
- **Models for the harness work:** DeepSeek V4.1 Flash and Qwen 3.6 35B (China, RCP), Gemma 4 31B (USA, CSCS) and Apertus v1.5 70B (Switzerland, CSCS). All four read images.
- **Grader:** DeepSeek V4.1 Flash shown the figures of the question and the solution, chosen after comparing six graders; it gives about 3% of a part fewer points than reference grades on random answers ([graders](results/graders-v2.md)).
- **Limits of an answer:** 48,000 tokens, reasoning included, or 590 seconds (290 for Gemma and Apertus), for all the requests of each agent together; a strategy of several agents gives each of them that budget. CSCS ends a request after ten minutes (five for Gemma and Apertus 70B) and keeps nothing, so the pipeline cuts off just before and keeps what was written.
- **Rate:** 15 requests per minute per key, over all models; the run scripts use 13. Baseline v2 took about 9 hours of answers and 4 hours of grading per run; a harness with several requests per answer takes proportionally longer.

## Where the results stand

Baseline v2 ([benchmark](results/benchmark-v2.md), [failure modes](results/failure-modes.md)): eight models answered the 278 parts twice. On the 108 parts without figures, the strong models score 83–94% and the weaker ones 37–50%; on the parts with figures every model does worse.

Harness 1, the continuation ([results](results/harness-1.md), [the tool](harnesses/continuation.md)): on the night of 14 November six of the eight models of v2 answered every part with one continuation for requests cut off at the time limit, and each answer was graded both on its first request alone and as continued, so both sides come from the same answers and server load. On the 241 parts of v3, DeepSeek rises from 69.1% to 84.1% (+14.9 points) and Qwen from 61.8% to 66.4% (+4.6), while Gemma and Apertus, which write their working into the answer, stay where they were; Kimi and GLM-5.3 Flash gain 34 and 23 points. These answers were given with v2's prompt, without the concise note, on another night than v3, so only the differences carry over, not the scores.

Baseline v3 ([benchmark](results/benchmark-v3.md)): the four models of the harness work answered the 241 parts of the ten civil engineering exams twice with the concise modifier (physics is left out from v3 on), graded by DeepSeek V4.1 Flash 1017. Qwen 3.6 35B scores 67% and DeepSeek 64% over all parts, Gemma 20% and Apertus 19%. Against v2 on the same parts, concise raises Qwen (+4.4 points) and Apertus (+3.6), leaves DeepSeek unchanged and lowers Gemma (−8.3); it shortens the answers but does not make DeepSeek's time-outs rarer.

The correct strategy with concise ([correct-v3](results/correct-v3.md)), a proposer and then a corrector, on the same parts twice: DeepSeek 75%, Qwen 67%, Gemma 24% and Apertus 19%. Against concise on the same parts, only DeepSeek gains clearly (+9.7 points), and mostly because the server was faster that night and fewer of its answers were left empty; where both first answers finished, the corrector adds about 3 points for DeepSeek and under 1 for Qwen and Apertus, for twice the time. Gemma's server wrote garbled text during much of run 1, so its comparison is not usable.

The RAG pilot ([rag-pilot](results/rag-pilot.md), [the harness part](harnesses/rag.md)): on 27 November the four models answered the 35 parts of Baustatik I and II three times with one continuation, with and without five excerpts of the course's material, mostly students' summaries, in every request, at the same time. With the excerpts, DeepSeek rises from 80.9% to 84.0%, Qwen from 52.6% to 56.8% and Gemma from 28.2% to 32.4%, while Apertus stays at about 6%. DeepSeek gains in all three runs, but the two exams have only six problems, so none of the differences can be told apart from chance. The excerpts add about 2,000 tokens to each request, and Gemma garbled more answers with them (29 against 17 of 105, which may still be chance, p = 0.07).

RAG on the full bench ([rag-full](results/rag-full.md)): from 27 to 29 November the same comparison ran five times on the 241 parts of the ten exams of v3. With the excerpts, DeepSeek rises from 83.9% to 86.7%, Qwen from 66.3% to 69.0%, Gemma from 27.5% to 28.9% and Apertus from 17.7% to 21.0%; the intervals of DeepSeek, Qwen and Apertus exclude zero, those of DeepSeek and Qwen only just. The gain is largest, and only clear, on the 95 parts whose question is text only, where every model gains 4.5 to 21.7 points; on the 146 parts whose question shows a figure, which include almost all calculations, no model gains measurably and Gemma loses. By kind of part, the explanations and the choices (true/false or multiple choice) gain and the calculations show no clear gain. Three of the explanations have a lecture definition as their solution that some documents of the corpus contain, and the models gain far more on them. In a blind comparison of 24 pairs of answers that the grader scored higher with the excerpts, the answer with the excerpts was the better one in 19 and never only by its wording; in the other 5 the comparison saw no difference. These groupings were chosen after seeing the results. Gemma's answers were garbled more often with the excerpts (210 against 116 of 1,205).

The correct strategy with the continuation ([correct-continue](results/correct-continue.md)), against the bare strategy with the continuation, both arms in the same nights, three runs each: with the continuation almost every answer finishes, so the difference is what the corrector adds. It adds 3.0 points for DeepSeek (82.9% → 85.9%, interval +0.9 to +5.2) and 1.2 for Apertus (18.4% → 19.5%), in every run; Qwen's +1.5 (66.4% → 67.9%) cannot be told from noise, and Gemma's −3.0 comes from a server that garbles whole exams at a time in both arms. Correct takes two to four times as long. The bare arm reproduces the baseline of the RAG run within a point.

What v2 can and cannot say:

- **Valid:** the comparison on the parts without figures, for six of the eight models, and that parts with figures, calculations and drawings are much harder.
- **Not valid as a ranking of the models:** the order over all parts. 431 answers were cut off, 339 of them empty, mostly at the time limit, which depends on how busy the server was; GLM-5.3 Flash and Kimi lose 40% and 54% of their points to empty answers but score about 90% on what they wrote.
- **Gemma:** 83 of its answers loop, repeating a phrase until cut off, which is probably a sampling setting rather than the model; without them it scores about 51% on the parts without figures instead of 37%.
- **Kimi:** the model used is `Kimi-K2.7-Code`, which the write-ups call Kimi K2.7.

## Known problems

- **Data:** every problem is an unreviewed draft; 11 parts score at most 15% for every strong model and need checking; 2 parts need a value from an earlier part that their text does not give.
- **Measurement:** the time limit makes the score depend on the server; the time limit is checked only when text arrives, so 7 answers ran 30 to 290 seconds over; answers cut off have no token count; there is no held-out set of exams yet for tuning harnesses.
- **Code** (from a review, not yet fixed): the analysis scripts count run 2 against graders that graded only run 1; `failures.py` and `analysis.py` count an ungraded answer differently; answers of one model with and without figures would be merged; an unclosed `<think>` block would reach the grader; a network error after the time limit loses the text; `--timeout 0` makes every request time out; the rate-limit pause does not stop requests already waiting.
- **Fixed with the harnesses:** the reasoning is kept, a report no longer mixes harnesses and warns about mixed prompt versions, and a budget holds for all the requests of an agent.

## The harness plan

| Strategy | Tools | Continuation | Excerpts | Modifiers |
|---|---|---|---|---|
| `bare` (one agent), `correct` (proposal and corrector), `judge` (three answers, a judge picks and corrects) | `sandbox` (calculation and plots, shared by all agents of an answer) | `continue` (a request cut off at the time limit is continued with its reasoning) | `rag-<name>` (excerpts of the course's material, retrieved beforehand for each part) | `concise` |

Each harness is one strategy, with or without the sandbox, with or without the continuation, with or without excerpts, and with or without each modifier: 48 combinations with one set of excerpts. Each is compared with the bare strategy alone on the same parts and models, at the same time. Later, Meta-Harness ([arXiv 2603.28052](https://arxiv.org/abs/2603.28052)) could search over these combinations; its proposer reads the full traces, which contain exam content, so the project's rule that solutions and rubrics never reach closed-model APIs decides what it may see.

## Rules on data

The exams live in a private dataset; exams, solutions and results stay out of public repositories, chats and cloud tools. `problemdb/data/` and `results/` are ignored by Git, the docs contain scores and charts but no exam text, and the commands never print exam text.

## Where to read more

| Folder | What it holds |
|---|---|
| [`system/`](system/pipeline.md) | the commands, files, options and limits |
| [`harnesses/`](harnesses/README.md) | one page per strategy, tool, modifier, the continuation and the excerpts |
| [`results/`](results/benchmark-v3.md) | baselines v2 and v3 (concise), the choice of the grader, the failure modes, and their figures |
| [`history/`](history/history.md) | how the project developed, the lab log of October and the report of baseline v1 |
