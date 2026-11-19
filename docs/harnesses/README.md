# Harnesses

A harness is how a model under test answers one part of an exam. Every harness is one **strategy**, optionally with **tools** and with any of the **modifiers**:

| Part | What it decides | Options | How many |
|---|---|---|---|
| [Strategy](#strategies) | which requests are sent and how their replies become one answer | `bare`, `correct`, `judge` | exactly one |
| [Tools](#tools) | what the model can do besides writing | none, or the `sandbox` (calculation and plots) | on or off, with any strategy |
| [Modifiers](#modifiers) | a change to every request of the answer | `concise` | each on or off, with any strategy; when on, in every request of every agent |

The proposal and corrector (`correct`) and the several answers and a judge (`judge`) are two strategies, so they never combine; either works with the sandbox. With three strategies, the sandbox and one modifier there are 12 harnesses.

## Status

| Part | Kind | Status | Page |
|---|---|---|---|
| `bare` | strategy | built | [strategies/bare.md](strategies/bare.md) |
| `concise` | modifier | built | [modifiers/concise.md](modifiers/concise.md) |
| `correct` | strategy | planned | [strategies/correct.md](strategies/correct.md) |
| `judge` | strategy | planned | [strategies/judge.md](strategies/judge.md) |
| `sandbox` | tools | planned | [tools/sandbox.md](tools/sandbox.md) |

## How it is built

```mermaid
flowchart LR
    Q["question and its figures<br/>(never the solution)"] --> ST
    subgraph HA["harness, such as judge+sandbox+concise"]
        ST["strategy<br/>bare | correct | judge<br/>exactly one"]
        TO["tools<br/>sandbox, or none"]
        MO["modifiers<br/>concise, ..."]
    end
    ST -->|"every request"| SE["Session, one per answer<br/>applies the modifiers, holds the budget<br/>of the whole answer, records the trace"]
    MO -.-> SE
    TO -.->|"shared by all agents"| SE
    SE --> LLM["model under test<br/>(llm.py)"]
    ST --> AN["answer text<br/>(later also its figures)"]
    SE --> TR["answer file: answer, harness and versions,<br/>requests, trace with the reasoning"]
    AN --> TR
```

The code is in [`harnesses/`](../../harnesses/), one file per strategy or modifier.

- **The Session** (`base.py`) is what `solve` lends the harness for one answer. Every model call goes through `Session.chat`, which applies the modifiers, gives the request what is left of the answer's budget (`--max-tokens` and `--time-limit` hold for all its requests together), and records the request in the answer's trace. Since there is one Session per answer, what it holds is shared by every agent of the answer, and the sandbox will be too.
- **A strategy** (`Strategy`) implements `answer(item_id, question, figures, session)` and returns the answer's text. It sees only what a student sees: the question and its figures, never the solution, the rubric or the grading notes.
- **A modifier** (`Modifier`) implements `apply(messages)`, which returns the messages to send instead.
- **A harness** (`Harness`) is one strategy with its modifiers, named after its parts: `bare`, `bare+concise`, later `judge+sandbox+concise`.

## Using one

```sh
uv run python pipeline.py solve <exams> --models <models> --harness bare --concise   # answers into <model>~bare+concise/
uv run python pipeline.py grade <exams> --model <grader>                              # grades every harness's answers
uv run python pipeline.py report <exams> --harness bare --concise                     # one report per harness
```

The bare strategy alone gives the answers of baseline v2 and keeps v2's folders; every other harness writes into `<model>~<harness>[-images]/`. Each answer records the harness's name, the versions of its parts, the number of requests and the full trace, with the model's reasoning. A report holds one harness only, so the charts and tables made from it never mix two. [docs/system/pipeline.md](../system/pipeline.md) has the details.

## Adding a strategy, tool or modifier

1. Write it in a new file in `harnesses/` and add it to `STRATEGIES` or `MODIFIERS` in `harnesses/__init__.py`; a modifier gets its command-line switch from there.
2. Give it a version, and bump the version whenever what it sends changes.
3. Add a page here and a test in `tests/test_pipeline.py`.
4. Compare it with the bare strategy alone on the same parts, models and runs, at the same time, so that the server's load is the same for both.
