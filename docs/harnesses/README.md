# Harnesses

A harness is how a model under test answers one part of an exam. Every harness is one **strategy**, optionally with **tools** and the **continuation**, and with any of the **modifiers**:

| Part | What it decides | Options | How many |
|---|---|---|---|
| [Strategy](#strategies) | which requests are sent and how their replies become one answer | `bare`, `correct`, `judge` | exactly one |
| [Tools](#tools) | what the model can do besides writing | none, or the `sandbox` (calculation and plots) | on or off, with any strategy |
| [Continuation](continuation.md) | what happens to a request cut off at the time limit | none, or `continue` (the request is continued with the model's reasoning so far) | on or off, with any strategy; when on, for every agent |
| [Modifiers](#modifiers) | a change to every request of the answer | `concise` | each on or off, with any strategy; when on, in every request of every agent |

The proposal and corrector (`correct`) and the several answers and a judge (`judge`) are two strategies, so they never combine; either works with the sandbox. With three strategies, the sandbox, the continuation and one modifier there are 24 harnesses.

## Status

| Part | Kind | Status | Page |
|---|---|---|---|
| `bare` | strategy | built | [strategies/bare.md](strategies/bare.md) |
| `correct` | strategy | built | [strategies/correct.md](strategies/correct.md) |
| `judge` | strategy | built | [strategies/judge.md](strategies/judge.md) |
| `sandbox` | tools | built | [tools/sandbox.md](tools/sandbox.md) |
| `continue` | continuation | built, measured as harness 1 | [continuation.md](continuation.md) |
| `concise` | modifier | built | [modifiers/concise.md](modifiers/concise.md) |

## How it is built

```mermaid
flowchart LR
    Q["question and its figures<br/>(never the solution)"] --> ST
    subgraph HA["harness, such as judge+sandbox+concise"]
        ST["strategy<br/>bare | correct | judge<br/>exactly one"]
        TO["tools<br/>sandbox, or none"]
        CO["continuation<br/>continue, or none"]
        MO["modifiers<br/>concise, ..."]
    end
    ST -->|"every request"| SE["Session, one per answer<br/>applies the modifiers, holds the budget<br/>of the whole answer, records the trace"]
    MO -.-> SE
    TO -.->|"shared by all agents"| SE
    CO -.->|"a request cut off at the time limit<br/>is sent again with its reasoning"| SE
    SE --> LLM["model under test<br/>(llm.py)"]
    ST --> AN["answer text<br/>(later also its figures)"]
    SE --> TR["answer file: answer, harness and versions,<br/>requests, trace with the reasoning"]
    AN --> TR
```

The code is in [`harnesses/`](../../harnesses/), one file per strategy or modifier.

- **The Session** (`base.py`) is what `solve` lends the harness for one answer. Every model call goes through `Session.chat`, which applies the modifiers, gives the request what is left of its agent's budget, and records the request in the answer's trace. Each agent has the budget of one bare answer, `--max-tokens` and `--time-limit`, across all its requests and code runs, so no agent is cut off sooner than a bare answer would be and no request outlasts the server's own limit; an answer of several agents costs more, which the answer file's `agents` shows. The sandbox belongs to the Session, so every agent of the answer shares it. Without the sandbox, the Session also lets a rerun resume a failed answer from the requests that went through, which `solve` keeps in `<item>.partial.json`, whatever the harness.
- **One agent** (`agent.py`, `respond`) sends one request, or, with the sandbox, runs the code in its replies until it writes its final answer. Every strategy uses it for each of its agents.
- **The continuation** (`continuation.py`) continues an agent's request cut off at the time limit, handing over the model's reasoning, with the budget of a bare answer on top of the agent's.
- **A strategy** (`Strategy`) implements `answer(item_id, question, figures, session)` and returns an `Answer`: the text, the sandbox files it hands in as figures, and the agent that wrote it. It sees only what a student sees: the question and its figures, never the solution, the rubric or the grading notes.
- **A modifier** (`Modifier`) implements `apply(messages)`, which returns the messages to send instead.
- **A harness** (`Harness`) is one strategy with its modifiers, named after its parts: `bare`, `bare+concise`, `bare+continue+concise`, `judge+sandbox+concise`.

## Using one

```sh
uv run python pipeline.py solve <exams> --models <models> --images --harness judge --sandbox --concise
                                       # answers into <model>~judge+sandbox+concise-images/
uv run python pipeline.py grade <exams> --model <grader> --images   # every harness's answers, with their figures
uv run python pipeline.py report <exams> --harness judge --sandbox --concise   # one report per harness
uv run python pipeline.py solve <exams> --models <models> --images --continuations 1 --concise
                                       # answers into <model>~bare+continue+concise-images/
```

The bare strategy alone gives the answers of baseline v2 and keeps v2's folders; every other harness writes into `<model>~<harness>[-images]/`. Each answer records the harness's name, the versions of its parts, the agent that wrote it, the figures it hands in, each agent's requests, tokens and seconds, the full trace with the model's reasoning, and every run of code. A report holds one harness only, so the charts and tables made from it never mix two. [docs/system/pipeline.md](../system/pipeline.md) has the details.

## Adding a strategy, tool or modifier

1. Write it in a new file in `harnesses/` and add it to `STRATEGIES` or `MODIFIERS` in `harnesses/__init__.py`; a modifier gets its command-line switch from there.
2. Give it a version, and bump the version whenever what it sends changes.
3. Add a page here and a test in `tests/test_pipeline.py`.
4. Compare it with the bare strategy alone on the same parts, models and runs, at the same time, so that the server's load is the same for both.
