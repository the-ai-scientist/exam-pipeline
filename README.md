# Exam pipeline: language models on ETH civil engineering exams

> Data Science Lab, ETH Zurich, Fall 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · Python, uv, OpenAI-compatible APIs (Swiss AI server at CSCS and EPFL's RCP)

In the Data Science Lab project "The AI Scientist", each team builds a benchmark for language models from the past exams of one ETH department. We work with exams of D-BAUG, the department of civil, environmental and geomatic engineering. The models answer real exam questions, a grader model scores their answers against the official solutions, and the project's goal is a leaderboard for the department and, later, a harness that helps the models do better.

This repository holds both halves of our benchmark. The question database, built by Théo Le Fur in [`problemdb/`](problemdb/README.md), stores each exam as JSON files with the official solution and a grading rubric for every part. The pipeline lets the models answer each part, has a grader score each answer per rubric criterion, and adds up the points for any selection of exams and question types.

**Terms.** An exam has problems, and a problem has parts; a part (an *item* in the code) is what we send in one request and score. A *model under test* answers the parts, and a *grader* scores the answers. A *part with figures* has a figure in its question or solution, and a model or grader *with figures* was shown them as images. A *run* is one answer from every model to every part; baselines v1 and v2 each have two runs. An answer is *cut off* when it reached the token or time limit and keeps what it wrote, *empty* when it was cut off before the model wrote anything, *never received* when the server ended the request without a reply, and *not graded* when the grader failed on it.

## What we measured

In baseline v2, eight open models answered the 278 parts of eleven D-BAUG exams twice (gpt-oss-120b, which reads no images, only the 108 parts without figures). DeepSeek V4.1 Flash graded the answers, shown the figures of the question and the solution. On the parts without figures, DeepSeek V4.1 Flash, GLM-5.3 Flash, Qwen 3.6 35B, Kimi K2.7 and gpt-oss-120b score between 83% and 94%, far ahead of the two Apertus models and Gemma 4 31B (37–50%). The parts with figures come mostly from the engineering exams and are harder for every model; there GLM-5.3 Flash and Kimi K2.7 lose most of their points to answers cut off at the time limit, and how many answers reach that limit depends on how busy the server was. The problems are still unreviewed drafts, so these scores are preliminary.

![Score of each model on the parts without figures](docs/results/figures/baseline-v2/overall.png)

- [Summary of the system](docs/summary.md): the whole pipeline on one page, from the exams to the charts, with the harnesses and what is known to be wrong.
- [Harnesses](docs/harnesses/README.md): how a model answers a part, as one strategy combined with modifiers, one page each.
- [Baseline v2](docs/results/benchmark-v2.md): the scores of eight models on eleven exams, two runs, and where the models lost their points.
- [Choosing the grader](docs/results/graders-v2.md): six graders compared on the same answers and checked against reference grades on 75 answers.
- [Failure modes](docs/results/failure-modes.md): which kinds of questions the models fail, whether they run out of time or answer wrongly, and whether they use the figures.
- [Harness 1, the continuation tool](docs/results/harness-1.md): answers cut off at the time limit are continued in a second request given the model's reasoning so far, with each model's score before and after on the same answers.
- [RAG pilot](docs/results/rag-pilot.md): the four models answer the two Baustatik exams with and without excerpts of the course's material, mostly students' summaries, with the scores, the costs and which documents the excerpts came from.
- [RAG on the full bench](docs/results/rag-full.md): the same comparison on the ten exams of v3, with the change in score per exam and per answer type, the costs, Gemma's garbled answers and which documents the excerpts came from.
- [How the project developed](docs/history/history.md): what we tried before, from a pilot on one exam to the first baseline, and why we changed course.

## How it works

```mermaid
flowchart TD
    DB["<b>problemdb/data/{subject}/{exam}/</b><br/>exams as JSON: questions, solutions, rubrics, figures"]
    DB -->|"solve: each model under test answers each part through a harness,<br/>seeing only the question and its figures"| A["answers/"]
    A -->|"grade: the grader scores each answer per rubric criterion,<br/>seeing the solution and its figures"| G["grades/"]
    G -->|"report: points per grader, model and run, as CSV"| R["_reports/"]
    R --> AN["analysis.py<br/>charts of the models"]
    R --> GD["graders.py<br/>comparison of the graders"]
    R --> F["failures.py<br/>where the models fail"]
```

Each part of an exam is sent on its own, with the exam's instructions and the problem's introduction. A model under test never sees the solution, the rubric or the grading notes; a test checks this. The grader replies with a score for every criterion, chosen from the scores the criterion allows, and the pipeline checks each reply before accepting it. Every answer and grade is a file of its own that records a fingerprint of what the model saw, so a run can be stopped and continued, and a later correction in the database shows which results it affects. [docs/system/pipeline.md](docs/system/pipeline.md) describes each command.

## How to run

The pipeline and the database share one [uv](https://docs.astral.sh/uv/) environment (Python 3.12, exact package versions in `uv.lock`). The Swiss AI key goes into `~/dslab-private/.env`, copied from `env.example`, so it never appears in the repository or the shell history. The tests run offline on an invented exam in [`examples/`](examples/README.md).

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
cd exam_pipeline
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
G=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash
uv run python pipeline.py solve $E --models $M --images --allow-draft
uv run python pipeline.py grade $E --model $G --images --allow-draft
uv run python pipeline.py report $E --allow-draft
uv run python pipeline.py view $E --solver $M --images --allow-draft   # answers next to the solutions
```

`--allow-draft` is needed while the problems are still drafts. The same commands take a subject folder or the whole `problemdb/data`, and filters such as `--no-figures` or `--type choice` choose the parts. The benchmark runs themselves are scripts in [`runs/`](runs/README.md), started with `caffeinate -is zsh runs/<script>` so the Mac stays awake, and `runs/rebuild_figures.sh` redraws every chart of the docs from the saved results.

## Data protection

The project's rules keep solutions and rubrics away from closed-model APIs, and keep exams, solutions and results out of public repositories, chats and cloud tools. The exams live in a private Hugging Face dataset and are pulled into `problemdb/data`, which Git ignores; answers, grades, reports and logs go to `results/`, which Git ignores as well. The docs contain scores and charts but no exam text. `grade`, the only step that sends solutions, refuses any model not run by CSCS (`CSCS-Inference/`) or EPFL's RCP (`RCP-AIaaS/`), except a model on this computer. The commands never print exam text.

## Repository map

```text
pipeline.py          the commands solve, grade and report
harnesses/           how a model answers a part: strategies (bare, correct, judge), the sandbox, the continuation,
                     the excerpts of course material (rag), modifiers (concise)
retrieval.py         finds the excerpts of course material for each part, before a run (needs uv sync --extra rag)
exams.py             reads the exams of the database: checks, items, filters
prompts.py           the instructions for the models under test and the grader
exam_items.py        the shape of items, answers and grades, and the check of the grader's replies
llm.py               the connection to the server, its rate limit, and fake models for the tests
analysis.py          charts and bootstrap statistics of a report
graders.py           agreement, bias and costs of several graders on the same answers
failures.py          where the models fail: kinds of part, empty and wrong answers, runs, rubric steps
tools.py             helper commands: models, vision, view
common.py, images.py shared helpers: files, names, images
runs/                the scripts of each benchmark run, and rebuild_figures.sh
docs/                summary.md (the whole system), system/ (commands), harnesses/ (one page per strategy and
                     modifier), results/ (the write-ups and their figures), history/ (the story, the lab log, v1)
examples/            an invented exam with planted answers, for the tests
tests/               offline tests of the pipeline
problemdb/           the question database: format, conversion rules, checks and sync, with its own README and tests
results/             answers, grades and reports, in v1/, v2/ and _archive/ (ignored by Git)
```
