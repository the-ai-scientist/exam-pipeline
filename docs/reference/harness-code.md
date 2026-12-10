# The harness code

This page is for someone changing or extending the harnesses. What each component does and why is in [harnesses.md](../harnesses.md), and the sandbox, which was built but not measured, has its own page ([sandbox.md](sandbox.md)).

## How the components fit together

A harness is one strategy (`bare`, `correct` or `judge`), optionally with the sandbox, the continuation and excerpts of course material, and with any of the modifiers (`concise`). It is named after its parts, such as `bare+continue`, `correct+continue+rag-courses` or `judge+sandbox+concise`, and its answers go into a folder of that name.

```mermaid
flowchart LR
    Q["question and its figures<br/>(never the solution)"] --> ST
    subgraph HA["harness, such as correct+continue+rag-courses"]
        ST["strategy<br/>bare | correct | judge<br/>exactly one"]
        TO["tools<br/>sandbox, or none"]
        CO["continuation<br/>continue, or none"]
        RA["excerpts<br/>rag-&lt;name&gt;, or none"]
        MO["modifiers<br/>concise, ..."]
    end
    RA -.->|"the part's excerpts, before<br/>the question in every request"| SE
    ST -->|"every request"| SE["Session, one per answer<br/>applies the modifiers, holds the budget<br/>of each agent, records the trace"]
    MO -.-> SE
    TO -.->|"shared by all agents"| SE
    CO -.->|"a request cut off at the time limit<br/>is sent again with its reasoning"| SE
    SE --> LLM["model under test<br/>(llm.py)"]
    SE --> TR["answer file: answer, harness and versions,<br/>requests, trace with the reasoning"]
```

The code is in [`harnesses/`](../../harnesses/), one file per component.

- **The Session** (`base.py`) is what `solve` lends the harness for one answer. Every model call goes through `Session.chat`, which applies the modifiers, gives the request what is left of its agent's budget, and records the request in the answer's trace. Each agent has the budget of one bare answer, `--max-tokens` and `--time-limit`, across all its requests and code runs, so no agent is cut off sooner than a bare answer would be and no request outlasts the server's own limit. Without the sandbox, the Session also lets a rerun resume a failed answer from the requests that went through, which `solve` keeps in `<item>.partial.json`.
- **One agent** (`agent.py`, `respond`) sends one request, or, with the sandbox, runs the code in its replies until it writes its final answer. Every strategy uses it for each of its agents.
- **The continuation** (`continuation.py`) continues an agent's request cut off at the time limit, handing over the model's reasoning, with the budget of a bare answer on top of the agent's.
- **The excerpts** (`rag.py`) are read from a `passages.json` that [`retrieval.py`](../../retrieval.py) wrote before the run. The Session adds the part's excerpts to the first user message of every request, after the figures and before the question's text.
- **A strategy** (`Strategy`) implements `answer(item_id, question, figures, session)` and returns an `Answer`: the text, the sandbox files it hands in as figures, and the agent that wrote it. It sees only what a student sees, never the solution, the rubric or the grading notes.
- **A modifier** (`Modifier`) implements `apply(messages)`, which returns the messages to send instead.

Each component has a version, recorded in the answer file, and the version changes whenever what the component sends changes. The prompts of every component are in [`prompts.py`](../../prompts.py).

To add a component, write it in a new file in `harnesses/`, register it in `harnesses/__init__.py`, give it a version, add a test in `tests/`, and compare it with the bare strategy on the same parts and models at the same time.

## Building the course excerpts

The excerpts are found once, before the run, and saved in a `passages.json` that `solve --rag` reads.

```sh
uv sync --extra rag          # LangChain, PyMuPDF, rank_bm25 and sentence-transformers, only needed here
uv run python retrieval.py <exams> --corpus ../rag-corpus --name rag-courses --k 5 --per-source 2
                             # writes results/rag/rag-courses/passages.json, chunks.jsonl and review.md
uv run python pipeline.py solve <exams> --models <models> --images --continuations 1 \
    --rag results/rag/rag-courses/passages.json
                             # answers into <model>~bare+continue+rag-courses-images/
uv run python pipeline.py report <exams> --continuations 1 --rag results/rag/rag-courses/passages.json
```

- **Passages.** Each PDF of the corpus is read page by page with PyMuPDF and split by LangChain's `RecursiveCharacterTextSplitter` into passages of about 1,000 characters, of which 150 overlap with the next passage. Only the passages of the part's own course are searched.
- **Two queries and two searches.** A part is searched with its question alone and with its question after the problem's introduction, each by BM25 on words and numbers (`rank_bm25`) and by the cosine similarity of `BAAI/bge-m3` embeddings, a multilingual model that runs locally. The question alone keeps the parts of one problem from all getting the same excerpts, since the introduction is often longer than the question.
- **Fusion.** The top 50 of the four rankings are combined by reciprocal rank fusion, each passage scoring 1/(60 + rank) in each ranking, and the best 5 are kept, at most 2 from one downloaded file. A zip counts as one file however many PDFs it holds.
- **On a Mac** the embeddings run on the CPU (`--device cpu`), because PyTorch's Apple GPU backend crashed on macOS 14.

`retrieval.py` prints counts only. Its `review.md` shows each part's question next to its excerpts, for checking the search by eye. It contains exam text, so it stays on the computer that ran it. `solve` refuses to start when a selected part has no excerpts in the file. The harness is named after the retrieval (`--name`), so excerpts from another corpus or with other settings never share a folder, and the answer's `harness_version` records the corpus's fingerprint and the number of excerpts, such as `rag-courses 1 (corpus f0840599d715, 5 excerpts)`.

The excerpts are only as good as the PDFs' text. Tables and formulas extract poorly or not at all: in the stiffness-method tables of Baustatik II, 5.7% of the characters are symbols that PyMuPDF cannot turn into text, and some tables are mostly graphics. A new course needs its material collected, checked for solutions of the benchmark's questions and listed in the corpus's manifest ([`runs/2026-11-27_rag_corpus.py`](../../runs/2026-11-27_rag_corpus.py)).
