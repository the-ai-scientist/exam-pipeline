# Open-weight language models on ETH civil engineering exams: a benchmark and inference-time harnesses

> Data Science Lab, ETH Zurich, autumn 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · team of Léo Hof and Théo Le Fur

## Overview

In the Data Science Lab project "The AI Scientist", each team builds a benchmark for language models from the past exams of one ETH department, and then a harness that helps the models answer better. We worked with the exams of D-BAUG, the Department of Civil, Environmental and Geomatic Engineering. The project had four objectives:

1. Turn written exams and their official solutions into a question database with a grading rubric for every part.
2. Measure how well open-weight models on the Swiss AI infrastructure answer these questions, many of which show a figure.
3. Check that a grading model scores the answers reliably against the rubrics, and find where the models lose their points.
4. Build components around the model's requests, an inference-time harness, and measure what each component changes.

Three roles appear throughout. The **model under test** answers the exam questions. The **harness** is the code that turns a question into one or more requests to that model and decides which answer is handed in. The **grader** is a separate model that scores each answer against the official solution and its rubric.

## Benchmark and evaluation pipeline

The benchmark consists of ten past written exams of D-BAUG courses, from Baustatik and Grundbau to Hydrology and Verkehrsplanung. Each exam was converted, with its official solution, into the JSON format of the question database that Théo built ([`problemdb/`](problemdb/README.md)). Every part has a rubric of criteria with the points each may earn, and the figures of the question and of the solution are stored as separate images.

| | |
|---|---|
| Exams | 10, nine in German and one in English |
| Problems and parts | 86 problems with 241 parts, 832.5 points in all |
| Kinds of part | 123 calculations, 77 explanations, 22 choices (true/false and multiple choice), 19 drawings |
| Parts with a figure in the question | 146 of 241 |
| Models under test | eight in baseline v2, four vision-capable models in the harness experiments |
| Grader | DeepSeek V4.1 Flash, shown the figures of the question and of the solution |

<sub><i>Baselines v1 and v2 also included a physics exam (16 problems, 37 parts, so 278 parts in all), which we left out from baseline v3 on because it is not specific to civil engineering. [docs/benchmark.md](docs/benchmark.md#the-exams) gives the table per exam.</i></sub>

All models are open-weight models served by the Swiss AI inference service at CSCS and at EPFL's RCP. The harness experiments use four vision-capable models: DeepSeek V4.1 Flash, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B. Since 11 November the service lists DeepSeek V4.1 Flash as DeepSeek-V4.1-Flash-1017, which may be a newer version, so the results of the harness experiments name it DeepSeek V4.1 Flash 1017. Each answer has a budget of tokens and time, set by the servers' limits ([docs/benchmark.md](docs/benchmark.md#limits-of-an-answer)).

```mermaid
flowchart LR
    db[("Question database<br/>10 exams, 241 parts")]
    corpus[("Course material<br/>(RAG only)")]
    harness["Harness<br/>continuation, corrector, RAG"]
    model["Model under test"]
    grader["Grader model<br/>DeepSeek V4.1 Flash"]
    report["Report<br/>scores and 95% intervals"]
    db -->|"question text and figures"| harness
    corpus -->|"five retrieved passages"| harness
    harness <-->|"requests and replies"| model
    harness -->|"the answer handed in"| grader
    db -->|"official solution, rubric<br/>and solution figures"| grader
    grader -->|"points per rubric criterion"| report
```

<sub><i>The official solutions and rubrics go only to the grader. The model under test sees the question with the exam's instructions and the problem's introduction, never the solution.</i></sub>

The pipeline has three steps, each a command of [`pipeline.py`](pipeline.py). `solve` has the models under test answer every part through a harness, `grade` has the grader score each answer criterion by criterion, and `report` sums the points into scores per model, exam and kind of part. A score is the share of the maximum points, in %. A difference between two configurations is given in percentage points, with a 95% interval from a paired bootstrap over the 86 problems. [docs/how-it-works.md](docs/how-it-works.md) follows one part of the synthetic example exam through every step.

We chose the grader after six models graded the same answers of baseline v2 and were compared with reference grades on 75 answers. On answers drawn at random, DeepSeek V4.1 Flash shown the figures gives about 3% of a part's points fewer than the reference ([docs/results/graders.md](docs/results/graders.md)).

## Harness development

The **original baseline** sends one request per part, with the question and its figures, and grades whatever comes back within the budget of 48,000 tokens and 590 seconds (290 seconds for Gemma and Apertus, whose server ends requests after five minutes). We then added three components ([docs/harnesses.md](docs/harnesses.md) shows the requests they send).

**The continuation.** The reasoning models were often still reasoning when the time limit stopped them, and handed in an empty answer: in baseline v2, 336 of the 339 empty answers came from the time limit. Since the time limit depends on the inference server load, it is not something the benchmark should measure. When a request is cut off at the time limit, the continuation sends the question again with the model's own reasoning so far and asks for the final answer at once.

**The corrector.** Once an answer is finished, it can still be wrong. With the corrector, the model under test first answers the part as before. A second request to the same model then receives the question and this first answer without its reasoning, checks it as an examiner would, and writes the answer that is handed in. If the correction is unusable, the first answer is handed in instead.

**Retrieval-augmented generation (RAG).** Students prepare for these exams with the course material, while the models see only the question. Before a run, a search over 230 documents of the ten courses (students' summaries and notes, exercise sheets and some lecture material) finds five passages for each part, by word matching (BM25) and by multilingual embeddings. These passages come before the question text in every request of that part.

The **continuation-only** configuration, the original baseline with one continuation, became the reference for every later experiment. The further configurations add RAG, the corrector or both to it. We also built a judge strategy, which picks and corrects the best of three answers, and a Python sandbox, but tried them on three parts only.

## Main results and findings

**The benchmark separates the models, and the parts with figures are the hard ones.** In baseline v2, DeepSeek V4.1 Flash earned the most points, 94% on the parts without figures and 67% over all parts. On the parts without figures, five of the eight models lie within 11 percentage points of each other. On the parts with figures, which include almost all calculations, the time limit decided much of the ranking. When the figures were removed, the written answers of DeepSeek and Qwen scored 15 to 20 percentage points lower, so the models do use them ([baseline](docs/results/baseline.md), [failure modes](docs/results/failure-modes.md)).

**The grader is close to the reference on typical answers, but not on disputed ones.** On the 25 answers on which the graders disagreed most, every grader was far from the reference grades, and a model's score moved by up to 11 percentage points from one grader to another. Large differences between models therefore hold under every grader, while the order of two close models can depend on it ([graders](docs/results/graders.md)).

**The time limit caused most of the reasoning models' losses, and the continuation recovers them.**

![Answers finished and score, before and after the continuation](docs/results/figures/harness-1/rerun_before_after.png)

<sub><i>The 278 parts of baseline v2, including the physics exam, answered on 14 November. "Before" is the first request graded on its own, "after" the same answer with one continuation, so both sides come from the same answers.</i></sub>

With one continuation, Kimi K2.7's score rose by 31.6 percentage points, GLM-5.3 Flash's by 21.1, DeepSeek's by 13.9 and Qwen's by 4.4, all with intervals that exclude zero. Gemma's and Apertus's scores did not change, because their cut-off answers already contained text that was graded. On the 241 parts without the physics exam, the differences move by at most 2.5 percentage points ([continuation](docs/results/continuation.md)).

**RAG and the corrector each add a few percentage points, and together 3.3 to 5.1.**

![Change in score with RAG, the corrector or both, against the continuation only](docs/results/figures/2x2/harness_comparison.png)

| Model | Continuation only | + RAG | + corrector | + RAG + corrector |
|---|---|---|---|---|
| DeepSeek V4.1 Flash 1017 | 83.6% | 86.0% | 86.8% | 88.3% |
| Qwen 3.6 35B | 66.3% | 69.1% | 67.7% | 71.4% |
| Gemma 4 31B | 27.9% | 29.1% | 34.5% | 31.8% |
| Apertus v1.5 70B | 18.1% | 20.9% | 19.4% | 21.4% |

<sub><i>The 241 parts in three runs, with first answers of 27 and 28 November. The corrector checked the saved first answers of the two configurations without it, so its changes are measured on the same first answers. The changes in the chart are computed from unrounded scores.</i></sub>

With both components, every model scores higher than with the continuation only, and every interval excludes zero. The corrector alone raises every model's score, by 1.3 to 6.6 percentage points. RAG alone adds 1.1 to 2.8 percentage points in these three runs, but only Apertus's interval excludes zero; over all five runs of the RAG experiment, the gains were 1.4 to 3.2 percentage points, clear for Qwen and Apertus. The two components do not simply add up: for three of the models the corrector adds less to answers that already had RAG, although none of these differences can be told from chance, and Gemma scores 2.8 percentage points more with the corrector alone than with both, a difference whose interval includes zero ([combined](docs/results/combined.md)). Compared with single requests written in the same nights rather than on the same first answers, the corrector raised DeepSeek's score by 3.0 percentage points and Apertus's by 1.2, while the changes for Qwen and Gemma could not be told from chance ([corrector](docs/results/corrector.md)).

**RAG helps on the text-only parts, not on calculations with figures.** On the parts whose question is text only, RAG raised the scores by 4.5 to 21.7 percentage points. On the parts whose question shows a figure, which include almost all calculations, no model gained measurably and Gemma lost 3.2 percentage points. The passages make each request 1,600 to 2,100 tokens longer, and with them Apertus ran out of time more often and Gemma's answers were garbled more often ([RAG](docs/results/rag.md)).

These results come with several qualifications. The converted problems are unreviewed drafts and one model grades every answer, so the scores are preliminary. The intervals cover the choice of problems, not the variation between runs, which the results pages report separately. A score also depends on the inference server load, which is why the two configurations of a comparison ran at the same time or, for the corrector, worked on the same saved first answers. Finally, the harnesses were developed on the same ten exams they were measured on, so their gains could be smaller on new exams ([limits](docs/benchmark.md#limits)).

## Quick start

### Install and run the offline tests

The pipeline and the question database share one [uv](https://docs.astral.sh/uv/) environment (Python 3.12, exact package versions in `uv.lock`). The tests use fake models and need no key, network or real exam.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # if uv is not installed yet
git clone https://github.com/the-ai-scientist/exam-pipeline.git
cd exam-pipeline
uv sync
uv run pytest -q
```

### Run the pipeline on the synthetic example exam

[`examples/`](examples/README.md) contains a synthetic example exam in the database's format, with three parts, and planted answers for testing a grader. With `--fake`, canned replies stand in for the models, so the commands below run without a key and show the files of every step:

```bash
uv run python pipeline.py --fake --results /tmp/example solve examples/synthetic-ml/2026_hs --models fake/solver
uv run python pipeline.py --fake --results /tmp/example grade examples/synthetic-ml/2026_hs --model fake/grader
uv run python pipeline.py --results /tmp/example report examples/synthetic-ml/2026_hs
```

With a Swiss AI key (see below), the same commands without `--fake` and with real model names run real models on this exam.

### Access the exam data

Under the course's rules, the exams, solutions and the models' answers stay out of public repositories, so the exams are kept in a private Hugging Face dataset. With access to it, copy `problemdb/.env.example` to `problemdb/.env`, fill in the dataset ID and a Hugging Face token as the [database's README](problemdb/README.md#1b-environment-and-hugging-face) describes, and pull the exams into `problemdb/data/`:

```bash
uv run python problemdb/scripts/hf_sync.py pull
```

### Run an evaluation on the Swiss AI infrastructure

The key for the Swiss AI inference service goes into `~/dslab-private/.env`, outside the repository, copied from [`env.example`](env.example). Then, for one exam, with Gemma as the model under test and the continuation:

```bash
mkdir -p ~/dslab-private && chmod 700 ~/dslab-private
cp env.example ~/dslab-private/.env && chmod 600 ~/dslab-private/.env   # then add the key in an editor
uv run python pipeline.py models                                       # the models available
E=problemdb/data/hydrology/2019_hs
M=CSCS-Inference/google/gemma-4-31B-it
G=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
uv run python pipeline.py solve $E --models $M --images --max-tokens 48000 --time-limit 290 --continuations 1 --allow-draft
uv run python pipeline.py grade $E --model $G --images --allow-draft
uv run python pipeline.py report $E --continuations 1 --allow-draft
uv run python pipeline.py view $E --solver $M --images --allow-draft   # the answers next to the solutions, as a web page
```

`--allow-draft` is needed while the problems are unreviewed drafts, and the continuation needs a time limit, which is 590 seconds for the models on RCP. The commands also take a subject folder or the whole `problemdb/data`, and `--harness correct` or `--rag <passages.json>` add the corrector or RAG. [docs/reference/commands.md](docs/reference/commands.md) lists every option.

### Reproduce the experiments

Each experiment is a script in [`runs/`](runs/README.md), with its settings explained in its header, and is started with `zsh runs/<script>`. A script that stops can be started again and continues where it stopped. The scripts that redraw the figures of the docs read the saved answers and grades in `results/`, which are not in the repository, so they work only once the experiments have been run again. RAG also needs `uv sync --extra rag` and the course material, which is not ours to publish and is not in the repository.

## Documentation

**Methodology**
- [docs/how-it-works.md](docs/how-it-works.md): one part of the synthetic example exam through every step, with the files each step writes
- [docs/benchmark.md](docs/benchmark.md): the exams, the models, the limits of an answer, the grader, scores and intervals, data protection and limits
- [docs/harnesses.md](docs/harnesses.md): each component of the harness and the requests it sends

**Results**, one page per experiment, each starting with a short summary
- [baseline.md](docs/results/baseline.md): baselines v2 and v3
- [graders.md](docs/results/graders.md): the choice and validation of the grader
- [failure-modes.md](docs/results/failure-modes.md): where the models of baseline v2 lose their points
- [continuation.md](docs/results/continuation.md), [corrector.md](docs/results/corrector.md), [rag.md](docs/results/rag.md) and [combined.md](docs/results/combined.md): the harness experiments

**Reference**
- [docs/reference/](docs/reference/commands.md): every command and option, the files of the repository, the harness code and the sandbox
- [runs/README.md](runs/README.md): the script of each experiment and the scripts that redraw the figures
- [problemdb/README.md](problemdb/README.md) and [problemdb/CONVENTIONS.md](problemdb/CONVENTIONS.md): the question database and its conversion rules
- [docs/archive/](docs/archive/README.md): the earlier reports as they were written, and the [timeline](docs/archive/history.md#timeline) of all experiments

## Repository structure

```text
pipeline.py     the commands solve, grade and report, and helper commands such as view
harnesses/      the harness: strategies (bare, correct, judge), the continuation, RAG, the concise note and the sandbox
retrieval.py    the retrieval of the RAG passages, before a run
*.py            reading the database, prompts, the server connection, charts and statistics
problemdb/      the question database: format, conversion rules, checks and sync, with its own tests
runs/           one script per experiment, and the scripts that redraw the figures
docs/           methodology, results, reference and archive
examples/       the synthetic example exam with planted answers
tests/          offline tests of the pipeline
results/        answers, grades and reports (not in the repository)
```

[docs/reference/commands.md](docs/reference/commands.md#files) describes each file.

## Data access and limitations

The exams, solutions and the models' answers stay out of the repository: the exams live in a private Hugging Face dataset, and `problemdb/data` and `results/` are ignored by Git. `grade`, the only step that sends solutions, refuses any model not run by CSCS or RCP, and the commands print counts, IDs and points but never exam text. Every example of exam content in the docs comes from the synthetic example exam. [docs/benchmark.md](docs/benchmark.md#data-protection) gives the rules in full.

Without access to the dataset, a reader can run the tests and the pipeline on the synthetic example exam, with fake models or, with a Swiss AI key, with real ones, and can read every script, figure and results page. Running the benchmark itself requires access to the exam dataset and a Swiss AI key, and the RAG experiments also require the course material, which we cannot distribute. The figures in the docs are drawn from result files that are not in the repository.

The limits of the results are listed in [docs/benchmark.md](docs/benchmark.md#limits): the problems are unreviewed drafts, one model grades every answer, most structural exams have only three to five problems, the inference server load changes the scores of the models that reach the time limit, each part is answered on its own, and no exams were held out from the development of the harnesses.
