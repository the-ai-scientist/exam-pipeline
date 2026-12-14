# Open-weight language models on ETH civil engineering exams: a benchmark and inference-time harnesses

> Data Science Lab, ETH Zurich, autumn 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · team of Léo Hof and Théo Le Fur

## Overview

This project investigates how well open-weight language models solve university-level engineering problems, and whether inference-time interventions improve their performance. We built a multimodal benchmark from ten past written exams of ETH Zurich's Department of Civil, Environmental and Geomatic Engineering (D-BAUG). It contains 241 questions with official solutions and grading rubrics, and 146 of them include a figure.

An automated pipeline runs the models on the Swiss AI inference infrastructure and scores each answer against its rubric with a separate grader model, which we validated against reference grades. A failure-mode analysis of the baseline showed that some models lost more points to timeouts than to wrong answers, and that questions with figures were the hardest. We then developed four harness components and measured their effect: a concise prompt note, a timeout continuation, an answer corrector, and retrieval-augmented generation (RAG) from course material.

## Benchmark and evaluation pipeline

Each exam was converted, together with its official solution, into the JSON format of our question database ([`problemdb/`](problemdb/README.md)). An exam problem consists of one or more questions (called parts in the database), and every question has a rubric of criteria with the points each criterion can earn.

| | |
|---|---|
| Exams | 10 D-BAUG courses, from Structural Analysis and Foundation Engineering to Hydrology and Transport Planning; 9 in German, 1 in English |
| Problems and questions | 86 problems with 241 questions, 832.5 points in total |
| Question types | 123 calculations, 77 explanations, 22 multiple-choice or true/false, 19 drawings |
| Questions with a figure | 146 |
| Models under test | 8 in baseline v2, 6 in the continuation experiment, and 4 vision-capable models in the later harness experiments: DeepSeek V4.1 Flash, Qwen 3.6 35B, Gemma 4 31B and Apertus v1.5 70B |
| Grader | DeepSeek V4.1 Flash, given the question and solution figures |

<sub><i>Baselines v1 and v2 and the continuation experiment also included a physics exam, which the later experiments left out because it is not specific to civil engineering. The [benchmark description](docs/benchmark.md#the-exams) gives statistics per exam.</i></sub>

```mermaid
flowchart LR
    db[("Question database<br/>10 exams, 241 questions")]
    corpus[("Course material")]
    harness["Harness<br/>continuation, corrector, RAG"]
    model["Model under test"]
    grader["Grader model"]
    report["Report<br/>scores per model,<br/>exam and question type"]
    db -->|"question and figures"| harness
    corpus -->|"retrieved passages<br/>(RAG only)"| harness
    harness <-->|"requests and responses"| model
    harness -->|"final answer"| grader
    db -->|"question, solution,<br/>rubric, figures"| grader
    grader -->|"points per criterion"| report
```

<sub><i>Only the grader receives the official solutions and rubrics. The model under test never sees them.</i></sub>

[`pipeline.py`](pipeline.py) implements the three steps. `solve` runs the model under test on each question through a harness, which controls the requests sent to the model and returns the final answer. `grade` sends the question, the final answer, the official solution and the rubric to the grader, which scores each rubric criterion. `report` aggregates the points into scores per model, exam and question type. A score is the percentage of the maximum points. Differences between configurations are reported in percentage points (pp), with 95% confidence intervals that show how much a result depends on which problems are in the benchmark ([scores and statistics](docs/benchmark.md#scores-and-statistics)). We call a difference statistically significant when its interval excludes zero, without correcting for multiple comparisons.

A single request may use 590 seconds, or 290 seconds for Gemma and Apertus, whose server ends requests after five minutes. In the harnesses, each agent of an answer and each continuation has a budget of this size ([inference constraints](docs/benchmark.md#inference-constraints)).

[How the pipeline works](docs/how-it-works.md) follows one question of the synthetic example exam through every step.

## Harness development

The original baseline sends a single request per question. We developed four components on top of it ([harness components](docs/harnesses.md)):

- **Concise note.** A paragraph added to the system message asks the model to reason only as far as the question needs and to write its final answer as soon as it is confident. It was meant to prevent timeouts. In v3, answers got a fifth to a third shorter, but timeouts were not rarer. Later experiments therefore use the continuation instead.
- **Timeout continuation.** Each request has a fixed time limit, set just under the point where the CSCS server ends a request. Whether a model reaches it depends both on how long it reasons and on the server's throughput. In baseline v2, 336 of the 339 empty answers came from requests that hit the limit before the model had written anything. The continuation reduces the impact of this server-side constraint: a timed-out request is continued once with the question and the model's reasoning so far, and the model is asked for its final answer.
- **Corrector.** The model under test answers first. A second request to the same model receives the question and this answer without its reasoning, checks it as an examiner would, and writes the final answer.
- **Retrieval-augmented generation (RAG).** Before a run, five passages per question are retrieved from the course material of the ten courses (student summaries, exercise sheets and lecture material), using BM25 and multilingual embeddings. The passages are added to every request for that question.

All experiments from 27 November on include the continuation, so the continuation-only configuration is the reference for RAG and the corrector. A judge strategy and a Python sandbox are also implemented, but in our first tests they did not improve the answers, so we did not pursue them ([details](docs/harnesses.md#implemented-but-not-pursued-the-judge-and-the-sandbox)).

## Main results and findings

![Each model's score with one request, with the timeout continuation and with its best harness](docs/results/figures/2x2/ladder.png)

<sub><i>From one request to the best harness, every model's score rises by 3 to 20 pp. The continuation mainly helps DeepSeek and Qwen, which reason before they answer. RAG and the corrector, picked per model after the runs, add another 3.3 to 6.6 pp. The [table of every configuration](docs/results/combined.md#every-configuration-on-the-241-questions) gives the scores behind each dot.</i></sub>

### Baseline performance and multimodal reasoning

With a single request per question, DeepSeek V4.1 Flash scored highest in baseline v2 (278 questions, including the physics exam): 94% on the questions without figures and 67% overall. On the questions without figures, five of the eight models scored within 11 pp of each other. The questions with figures, which include most calculations, were much harder. Kimi K2.7 and GLM-5.3 Flash lost more points to timeouts than to wrong answers, while Qwen 3.6 35B and the weaker models lost their points mainly on wrong answers. In reruns on another day without the figures, DeepSeek's and Qwen's written answers to these questions scored 15–20 pp lower, which indicates that the models use the visual information. Details: [baselines](docs/results/baseline.md), [failure modes](docs/results/failure-modes.md).

### Automated grader reliability

We compared six candidate graders with reference grades on 75 answers of baseline v2: 50 sampled at random within six groups, by where the question had figures and whether the graders agreed, and the 25 on which the graders disagreed most. On the 50 sampled answers, DeepSeek V4.1 Flash with figures awarded on average about 3% of a question's points less than the reference. On the 25 answers with the most disagreement between graders, every grader deviated substantially from the reference. Graded by each of the seven complete grading passes (three of the graders graded both without and with the figures), the same answers of Qwen 3.6 35B scored up to 11 pp apart, the largest spread of any model. Large differences between models held under every grader, but models a few pp apart could swap places depending on the grader. Details: [grader validation](docs/results/graders.md).

### Impact of timeout continuation

![Change in score with the timeout continuation, per model](docs/results/figures/harness-1/continuation_change.png)

<sub><i>The 95% confidence intervals come from resampling the 86 exam problems. They show how much each change depends on which exam problems are in the benchmark ([scores and statistics](docs/benchmark.md#scores-and-statistics)).</i></sub>

The gains of Kimi, GLM, DeepSeek and Qwen are statistically significant. These models reason before they answer, so a request that times out usually has no answer text yet and scores 0. Gemma and Apertus write their working directly into the answer, so their timed-out responses already contained text the grader could score, and the continuation changed their scores by only 0.1 pp. Details: [timeout continuation](docs/results/continuation.md#without-the-physics-exam).

### Effect of the combined harness

![Change in score with RAG, the corrector or both, against the continuation only](docs/results/figures/2x2/harness_comparison.png)

<sub><i>Results cover 241 questions from 10 exams over three runs. The 95% confidence intervals come from resampling the 86 exam problems.</i></sub>

Adding both components raised every model's score by 3.3–5.1 pp over the continuation alone, all statistically significant. On their own, the corrector raised all four scores significantly, while retrieval raised only Apertus's significantly in these three runs. Here the corrector checked the same saved initial responses; in a separate comparison in which both configurations generated their own initial responses, only DeepSeek's gain from the corrector was significant. Gemma 4 31B scored highest with the corrector alone (34.5%, against 31.8% with both), but the interval of that difference (−5.7 to +0.6 pp) includes zero. Details: [combined harness](docs/results/combined.md), [corrector](docs/results/corrector.md).

### Effect of RAG with and without figures

Over all questions of the full RAG experiment (five runs), RAG raised every model's score by 1.4–3.2 pp, significantly only for Qwen and Apertus. In an exploratory split, the gains came mainly from the 95 questions without a figure in the question, where all four models improved significantly, by 4.5–21.7 pp. On the 146 questions with a figure, which include most calculations, no model improved significantly, and Gemma's score decreased significantly, by 3.2 pp. Details: [RAG](docs/results/rag.md).

## Quick start

### Installation and offline tests

The project uses [uv](https://docs.astral.sh/uv/) with Python 3.12. The tests use mock models and need no API key, network access or exam data.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh   # if uv is not installed yet
git clone https://github.com/the-ai-scientist/exam-pipeline.git
cd exam-pipeline
uv sync
uv run pytest -q
```

Two retrieval tests are skipped unless the optional RAG packages are installed with `uv sync --extra rag`.

### Synthetic example exam

[`examples/`](examples/README.md) contains a synthetic exam in the database format, with three questions and sample answers with known scores for testing a grader. With `--fake`, mock model responses replace the API calls:

```bash
uv run python pipeline.py --fake --results /tmp/example solve examples/synthetic-ml/2026_hs --models fake/solver
uv run python pipeline.py --fake --results /tmp/example grade examples/synthetic-ml/2026_hs --model fake/grader
uv run python pipeline.py --results /tmp/example report examples/synthetic-ml/2026_hs
uv run python pipeline.py --results /tmp/example view examples/synthetic-ml/2026_hs --solver fake/solver   # the answers next to the solutions, as a web page
```

The mock models return fixed answers and grades (5 of the 8 points), so this run only shows that the steps work together. `report` writes its tables to `/tmp/example/_reports/`, and `view` writes an HTML file and prints its path.

### Exam data access

The exams are stored in a private Hugging Face dataset. With access to it, configure `problemdb/.env` as described in the [question database README](problemdb/README.md#access-to-the-data) and download the exams into `problemdb/data/`:

```bash
uv run python problemdb/scripts/hf_sync.py pull
```

### Evaluation on the Swiss AI infrastructure

Store the Swiss AI API key in `~/dslab-private/.env`, outside the repository, using [`env.example`](env.example) as a template. The following commands evaluate Gemma 4 31B on one exam with the timeout continuation:

```bash
mkdir -p ~/dslab-private && chmod 700 ~/dslab-private
cp env.example ~/dslab-private/.env && chmod 600 ~/dslab-private/.env   # then add the key in an editor
uv run python pipeline.py models                                       # list the available models
E=problemdb/data/hydrology/2019_hs
M=CSCS-Inference/google/gemma-4-31B-it
G=RCP-AIaaS/deepseek-ai/DeepSeek-V4.1-Flash-1017
uv run python pipeline.py solve $E --models $M --images --max-tokens 48000 --time-limit 290 --continuations 1 --allow-draft
uv run python pipeline.py grade $E --model $G --images --allow-draft
uv run python pipeline.py report $E --continuations 1 --allow-draft
```

`--allow-draft` includes the problems that the database still marks as drafts. The continuation starts only after a timeout, so it needs `--time-limit`, which is 590 seconds for the models on RCP. `--harness correct` and `--rag <passages.json>` add the corrector and RAG; the [command reference](docs/reference/commands.md) lists all options.

### Reproducing the experiments

Each experiment is a script in [`runs/`](runs/README.md), with its settings documented in the header. A script that stops can be restarted and continues where it left off. The RAG experiments also need `uv sync --extra rag` and the course material. Some earlier scripts need the code and dataset revisions they were run with, the saved outputs of an earlier run or the matching RAG passages, and redrawing the published figures needs the saved result files, which are not in the repository; [`runs/README.md`](runs/README.md) gives the details for each script.

## Documentation

The findings above link to the report of each experiment. The three pages to read first are:

- [The benchmark](docs/benchmark.md): the exams, models, inference constraints, grader and statistics, and the limits of the results.
- [How the pipeline works](docs/how-it-works.md): one question of the synthetic example exam, followed from the question database to its score.
- [The combined harness](docs/results/combined.md): the final comparison of the corrector and RAG, both on top of the timeout continuation.

To run or extend the code, the [command reference](docs/reference/commands.md) lists the commands, options and files, the [harness code reference](docs/reference/harness-code.md) explains how to add a harness component, [`runs/README.md`](runs/README.md) lists the script of every experiment, and the [question database README](problemdb/README.md) describes the exam format and its [conversion rules](problemdb/CONVENTIONS.md).

## Repository structure

```text
pipeline.py     the commands solve, grade and report, and helpers such as view
harnesses/      harness strategies and components
retrieval.py    retrieval of the RAG passages, run before an experiment
problemdb/      question database: format, conversion rules, validation and sync
runs/           one script per experiment, and the scripts that draw the figures
docs/           methodology, results and reference
examples/       synthetic example exam and sample answers with known scores
tests/          offline tests
results/        answers, grades and reports (not in the repository)
```

The [file reference](docs/reference/commands.md#files) describes the remaining modules.

## Data access and limitations

The exams, official solutions and model answers are not public. The exams are stored in a private Hugging Face dataset, and `problemdb/data/` and `results/` are excluded from Git. `grade`, the only step that sends solutions, sends them only to models hosted by CSCS or RCP, or run locally. The commands print counts, IDs and points, never exam text, and all exam content shown in the docs comes from the synthetic example exam. The [data protection rules](docs/benchmark.md#data-protection) give the details.

Without private data or infrastructure, a reader can run the tests and the full pipeline on the synthetic example exam with mock models. With a Swiss AI API key, the same commands run real models on that exam. Running the benchmark requires access to the exam dataset and a Swiss AI key, and the RAG experiments also require the course material, which we cannot distribute. The figures in the docs are drawn from result files that are not in the repository.

The main limitations of the results ([details](docs/benchmark.md#limits)):

- **One grader.** A single model grades every answer, including its own, and was validated against reference grades on 75 answers of baseline v2.
- **Server load.** Inference speed varies between nights and affects the models that reach the time limit. Compared configurations therefore ran at the same time or on the same saved answers.
- **No held-out exams.** The harnesses were developed and evaluated on the same ten exams, so their gains may be smaller on new exams.

## License

The code is released under the [MIT License](LICENSE). The exam data, official solutions and course material are not part of the repository and are not covered by this license.
