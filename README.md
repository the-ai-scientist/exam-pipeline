# Exam pipeline: open language models on ETH civil engineering exams

> Data Science Lab, ETH Zurich, autumn 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · team of Léo Hof and Théo Le Fur · Python, uv, OpenAI-compatible APIs (Swiss AI server at CSCS and EPFL's RCP)

In the Data Science Lab project "The AI Scientist", each team builds a benchmark for language models from the past exams of one ETH department, and then a harness that helps the models answer better. We worked with the exams of D-BAUG, the department of civil, environmental and geomatic engineering. The models answer real exam questions, a grader model scores each answer against the official solution, and the scores add up per model, exam and kind of question.

The project had two halves. In the first, we built the benchmark: a question database of exams with their solutions and grading rubrics, a pipeline that has the models answer and grades them, a check of the grader against reference grades, and an analysis of where the models fail. In the second, we built components around a single request and measured what each one changes: a continuation for answers cut off at the time limit, a corrector that checks the first answer, and excerpts of the course's material added to every request (RAG).

## The benchmark

The benchmark has ten written exams of D-BAUG, from Baustatik and Grundbau to Hydrology and Verkehrsplanung: 86 problems with 241 parts and 832.5 points in all. Each exam was converted with its official solution into the JSON format of the question database that Théo built ([`problemdb/`](problemdb/README.md)), which gives every part a rubric of criteria with the points each may earn. Half of the parts are calculations, a third explanations, and the rest choices (true/false and multiple choice) and drawings, and 146 of the 241 parts show a figure in the question.

The models run on the Swiss AI server, which serves open-weight models at CSCS and at EPFL's RCP. Baseline v2 tested eight of them, among them Kimi K2.7 and GLM-5.3 Flash, and the harness work kept four that read images: DeepSeek V4.1 Flash, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B. Each answer may use 48,000 tokens and 590 seconds (290 for Gemma and Apertus, whose server stops requests at five minutes). DeepSeek V4.1 Flash, shown the figures of the question and of the solution, grades every answer. We chose it after six models graded the same answers and were checked against reference grades on 75 answers, and it gives about 3% of a part's points fewer than the reference.

## Results

![The four combinations of the corrector and the course excerpts, per model](docs/results/figures/2x2/2x2_scores.png)

<sub><i>Each square is one model and each corner one harness, all with the continuation: neither component (top left), the course excerpts (bottom left), the corrector (top right) or both (bottom right). Along each arrow, the change in percentage points with its 95% interval over the problems; blue arrows are changes whose interval excludes zero. Runs 1 to 3 on the 241 parts.</i></sub>

With the continuation and nothing else, DeepSeek earns 83.6% of the points, Qwen 66.3%, Gemma 27.9% and Apertus 18.1%. Adding both the corrector and the course excerpts raises every model's score, by 3.3 to 5.1 points, and every one of these intervals excludes zero ([combined.md](docs/results/combined.md#how-the-two-components-combine)). DeepSeek reaches 88.3% and Qwen 71.4%. For three of the models the corrector adds less to answers that already had the excerpts, though none of these differences can be told from chance, and Gemma scores 2.8 points more with the corrector alone than with both, a difference whose interval includes zero. In the RAG run the excerpts help mostly on the parts whose question is text only, while on the parts whose question shows a figure no model gains measurably and Gemma loses 3.2 points.

The largest single change came earlier and is not in this figure. In baseline v2, the reasoning models often ran out of time on the hardest parts while still reasoning, and handed in an empty answer. Continuing such a request once, with the model's own reasoning so far, raised Kimi's score by 31.6 points, GLM's by 21.1 and DeepSeek's by 13.9, on the same answers to the 278 parts of v2. From 25 November on, every experiment uses the continuation in all its harnesses.

The problems are unreviewed drafts and the grader is a model, so the scores are preliminary. A score also depends on how busy the servers were, which is why the two harnesses of a comparison ran at the same time or, for the corrector, worked on the same saved first answers.

## What we did, in order

| Dates (2026) | Experiment | What came out | Page |
|---|---|---|---|
| 11–23 Oct | a pilot on one exam, then the question database | our own pipeline, and the database as the only source of exams | [archive/history.md](docs/archive/history.md) |
| 23–24 Oct | baseline v1, eight models with 16,000 tokens | the reasoning models used all their tokens without answering on a third of their answers | [archive/baseline-v1.md](docs/archive/baseline-v1.md) |
| 1 Nov | baseline v2, eight models on eleven exams (the ten and a physics exam) with 48,000 tokens | DeepSeek highest, 94% on the parts without figures; on the parts with figures the time limit decides much of the ranking | [results/baseline.md](docs/results/baseline.md) |
| 1–4 Nov | choice of the grader | DeepSeek shown the figures, about 3% of a part stricter than the reference | [results/graders.md](docs/results/graders.md) |
| 5–6 Nov | failure modes of v2 | the strong models lose more points to empty answers than to wrong ones on calculations and parts with figures; without the figures, the written answers of DeepSeek and Qwen score 15 to 20 points lower | [results/failure-modes.md](docs/results/failure-modes.md) |
| 14 Nov | the continuation | +31.6 points for Kimi, +21.1 for GLM, +13.9 for DeepSeek, +4.4 for Qwen; Gemma and Apertus unchanged | [results/continuation.md](docs/results/continuation.md) |
| 23 Nov | baseline v3 with the concise note, physics left out | shorter answers but no fewer time-outs | [results/baseline.md](docs/results/baseline.md#baseline-v3-the-concise-note) |
| 24 Nov | the corrector, first run | most of DeepSeek's +9.7 came from a faster server, so harnesses are compared in the same night from then on | [results/corrector.md](docs/results/corrector.md#the-first-run-in-november) |
| 27–29 Nov | course excerpts, five runs | +1.4 to +3.2 points, clear on the text-only parts; on the parts with a figure no gain, and a loss for Gemma | [results/rag.md](docs/results/rag.md) |
| 8–9 Dec | the corrector with the continuation, both arms in the same nights | +3.0 points for DeepSeek and +1.2 for Apertus; Qwen and Gemma within noise | [results/corrector.md](docs/results/corrector.md) |
| 8–10 Dec | the corrector and the excerpts together | both together raise every model by 3.3 to 5.1 points | [results/combined.md](docs/results/combined.md) |

## Reading guide

1. [docs/how-it-works.md](docs/how-it-works.md) follows one part of an invented exam through every step, with the files each step writes.
2. [docs/benchmark.md](docs/benchmark.md) describes the exams, the models, the limits of an answer, the grader and the rules on data.
3. [docs/harnesses.md](docs/harnesses.md) describes each component of the harness and how it changes the requests.
4. [docs/results/](docs/results/) has one page per experiment, listed in the table above.
5. [docs/reference/](docs/reference/) is for working on the code: every command and option, the harness code and the sandbox.
6. [docs/archive/](docs/archive/README.md) keeps the earlier reports as they were written.

## How to run

The pipeline and the database share one [uv](https://docs.astral.sh/uv/) environment (Python 3.12, exact package versions in `uv.lock`). The Swiss AI key goes into `~/dslab-private/.env`, copied from `env.example`, so it never appears in the repository or the shell history. The tests run offline on the invented exam in [`examples/`](examples/README.md).

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
git clone https://github.com/the-ai-scientist/exam-pipeline.git
cd exam-pipeline
uv sync
uv run pytest -q
mkdir -p ~/dslab-private && chmod 700 ~/dslab-private
cp env.example ~/dslab-private/.env && chmod 600 ~/dslab-private/.env   # then add the key in an editor
```

The exams are pulled from the private Hugging Face dataset into `problemdb/data`, after setting up `problemdb/.env` as described in the [database's README](problemdb/README.md). Then, for one exam:

```bash
uv run python problemdb/scripts/hf_sync.py pull
E=problemdb/data/hydrology/2019_hs
M=CSCS-Inference/google/gemma-4-31B-it
G=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
uv run python pipeline.py solve $E --models $M --images --max-tokens 48000 --time-limit 290 --continuations 1 --allow-draft
uv run python pipeline.py grade $E --model $G --images --allow-draft
uv run python pipeline.py report $E --continuations 1 --allow-draft
uv run python pipeline.py view $E --solver $M --images --allow-draft   # answers next to the solutions
```

`--allow-draft` is needed while the problems are still drafts, and the continuation needs a time limit, which is 590 seconds for the models on RCP. The same commands take a subject folder or the whole `problemdb/data`, filters such as `--no-figures` choose the parts, and `--harness correct` or `--rag <passages.json>` add the other components of the harness ([harnesses.md](docs/harnesses.md)). The benchmark runs themselves are scripts in [`runs/`](runs/README.md), started with `caffeinate -is zsh runs/<script>` so that the Mac stays awake.

## Data protection

The exams, solutions and the models' answers stay out of the repository: the exams live in a private Hugging Face dataset, and `problemdb/data` and `results/` are ignored by Git. `grade`, the only step that sends solutions, refuses any model not run by CSCS or RCP, and the commands print counts, IDs and points but never exam text. Every example of exam content in the docs comes from the invented exam. [benchmark.md](docs/benchmark.md#data-protection) gives the rules in full.

## Repository map

```text
pipeline.py          the commands solve, grade and report
harnesses/           how a model answers a part: strategies (bare, correct, judge), the continuation, the course
                     excerpts (rag), the concise note and the sandbox
retrieval.py         finds the course excerpts for each part, before a run (needs uv sync --extra rag)
exams.py             reads the exams of the database: checks, items, filters
prompts.py           the instructions for the models under test and the grader
exam_items.py        the shape of items, answers and grades, and the check of the grader's replies
llm.py               the connection to the server, its rate limit, and fake models for the tests
analysis.py          charts and bootstrap statistics of a report
graders.py           agreement, bias and costs of several graders on the same answers
failures.py          where the models fail: kinds of part, empty and wrong answers, runs, rubric steps
tools.py             helper commands: models, vision, view
common.py, images.py shared helpers: files, names, images
runs/                one script per experiment, and the scripts that redraw the charts of the docs
docs/                how-it-works, benchmark and harnesses, then results/ (one page per experiment), reference/
                     (commands and code) and archive/ (earlier reports)
examples/            an invented exam with planted answers, for the tests and the examples in the docs
tests/               offline tests of the pipeline
problemdb/           the question database: format, conversion rules, checks and sync, with its own README and tests
results/             answers, grades and reports (ignored by Git)
```
