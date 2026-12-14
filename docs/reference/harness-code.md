# The harness code

This page is for someone changing or extending the harnesses. What each component does and why is in [harnesses.md](../harnesses.md), and the sandbox, which is implemented but was not evaluated, has its own page ([sandbox.md](sandbox.md)).

## How the components fit together

A harness is one strategy (`bare`, `correct` or `judge`), optionally with the sandbox, the continuation and RAG, and with any of the modifiers (`concise`). It is named after its components, such as `bare+continue`, `correct+continue+rag-courses` or `judge+sandbox+concise`, and its answers go into a folder of that name. The other pages call this combination a configuration; in the code it is the harness, while `--harness` picks only the strategy.

```mermaid
flowchart TD
    Q["question and its figures"] --> ST["strategy<br/>bare, correct or judge"]
    ST --> SE["Session<br/>one per answer"]
    OP["optional components<br/>sandbox, continuation,<br/>RAG passages, modifiers"] --> SE
    SE --> M["model under test"]
    SE --> A["answer file"]
```

The code is in [`harnesses/`](../../harnesses/), one file per component.

- **The Session** (`base.py`) is what `solve` lends the harness for one answer. Every model call goes through `Session.chat`, which applies the modifiers, gives the request what is left of its agent's budget, records it in the answer's trace and, without the sandbox, lets a rerun resume a failed answer from `<item>.partial.json`. Each agent has the budget of one bare answer across all its requests: `--max-tokens`, and `--time-limit`, which counts only the time spent on model requests.
- **One agent** (`agent.py`, `respond`) sends one request, or, with the sandbox, runs the code in its replies until it writes its final answer; every strategy uses it for each of its agents. A run of code has its own timeout of 60 seconds, outside the agent's time budget.
- **The continuation** (`continuation.py`) continues a request that timed out, passing on the model's reasoning, with a fresh budget of a bare answer.
- **RAG** (`rag.py`) reads the passages that [`retrieval.py`](../../retrieval.py) wrote before the run, and the Session adds the question's passages to the first user message of every request, after the figures and before the question's text.
- **A strategy** (`Strategy`) implements `answer(item_id, question, figures, session)` and returns an `Answer`: the text, the sandbox files it includes as figures, and the agent that wrote it. It sees only what a student sees, never the solution, the rubric or the grading notes.
- **A modifier** (`Modifier`) implements `apply(messages)`, which returns the messages to send instead.
- **The components** are in `bare.py`, `correct.py` and `judge.py` (the strategies), `concise.py` and `sandbox/` ([sandbox.md](sandbox.md)).

Each component has a version, recorded in the answer file, and the version changes whenever what the component sends changes. The prompts of every component are in [`prompts.py`](../../prompts.py), except RAG's introduction to the passages (`INTRO` in [`harnesses/rag.py`](../../harnesses/rag.py)).

To add a component, write it in a new file in `harnesses/` and give it a version. A strategy or a modifier is then registered in `harnesses/__init__.py` (`STRATEGIES` or `MODIFIERS`), which gives it its command-line option; another kind of component, like the continuation or RAG, also needs a field in `Harness`, its handling in `Session` (`harnesses/base.py`) and its options in `add_harness_arguments` and `chosen_harness` (`pipeline.py`). Then add a test in `tests/`, and compare it with the bare strategy on the same questions and models at the same time.

## Building the RAG passages

The passages are retrieved once, before the run, and the run then goes through the usual steps with the same harness options on `solve` and `report`:

```sh
# LangChain, PyMuPDF, rank_bm25 and sentence-transformers, only needed here
uv sync --extra rag
uv run python retrieval.py <exams> --corpus ../rag-corpus --name rag-courses
# writes results/rag/rag-courses/passages.json, chunks.jsonl and review.md
uv run python pipeline.py solve <exams> --models <models> --images \
    --max-tokens 48000 --time-limit 590 --continuations 1 \
    --rag results/rag/rag-courses/passages.json   # 290 s for Gemma and Apertus
# answers into <model>~bare+continue+rag-courses-images/
uv run python pipeline.py grade <exams> --model <grader> --images
uv run python pipeline.py report <exams> --continuations 1 \
    --rag results/rag/rag-courses/passages.json
```

The retrieval's `--name` names its output folder, `results/rag/<name>/`, and the harness, and so the folder of the answers. Use a fresh `--name` whenever the corpus or the retrieval settings change: with the same name, the new answers would go into the folder of the earlier ones, and `solve` would skip the questions already answered there. The answer's `harness_version` records the corpus's fingerprint and the number of passages, such as `rag-courses 1 (corpus f0840599d715, 5 excerpts)`, and `solve` refuses to start when a selected question has no passages in the file.

`retrieval.py` prints counts only. Its `review.md` shows each question next to its passages, for checking the retrieval by eye; it contains exam text, so it stays on the computer that ran it.

<details>
<summary>How the passages are retrieved</summary>

- **Passages.** Each PDF of the corpus is read page by page with PyMuPDF and split by LangChain's `RecursiveCharacterTextSplitter` into passages of about 1,000 characters, of which 150 overlap with the next passage. Only the passages of the question's own course are searched.
- **Two queries and two searches.** A question is searched with its text alone and with its text after the problem's introduction, each by BM25 on words and numbers (`rank_bm25`) and by the cosine similarity of `BAAI/bge-m3` embeddings, a multilingual model that runs locally, on the CPU by default (`--device`). The question alone keeps the questions of one problem from all getting the same passages, since the introduction is often longer than the question.
- **Fusion.** The top 50 of the four rankings are combined by reciprocal rank fusion, each passage scoring 1/(60 + rank) in each ranking, and the best `--k` (5 by default) are kept, at most `--per-source` (2 by default, 0 for no cap) from one downloaded file. A zip counts as one file however many PDFs it holds.

</details>

`retrieval.py` takes the same question filters as `pipeline.py`, such as `--items`. `--device mps` uses a Mac's GPU but crashes on macOS 14.

The passages are only as good as the PDFs' text: tables and formulas extract poorly or not at all. A new course needs its material collected, checked for solutions of the benchmark's questions and listed in the corpus's manifest ([`runs/2026-11-27_rag_corpus.py`](../../runs/2026-11-27_rag_corpus.py)).
