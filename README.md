# Exam pipeline: solving and grading ETH exams with language models

> Data Science Lab, ETH Zurich, Fall 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · Python, uv, OpenAI-compatible APIs (Swiss AI platform on CSCS)

In the Data Science Lab project "The AI Scientist", each team builds a benchmark for language models from the past exams of one ETH department. The models answer real exam questions, their answers are graded against the official solutions, and the expected result is a working harness, a leaderboard for the department and evidence of what helped.

This repository holds both halves of our benchmark. The question database built by my teammate Théo Le Fur, in [`problemdb/`](problemdb/README.md), stores each exam as JSON files in a fixed format, with the official solution and a grading rubric for every part, converted by the rules in [CONVENTIONS.md](problemdb/CONVENTIONS.md) and reviewed by a person. The pipeline reads these exams, lets the models under test answer each part, lets a grader model award points for each criterion of the rubric, and adds up the points for any selection of exams and question types.

I first wrote the pipeline to try the whole process on one exam, the Advanced Machine Learning exam of 2024, before the database existed. A model then split the exam into items, which I reviewed by hand. When the database was merged into this repository in October 2026, it became the only source of exams, and the steps that split exams were removed; their tests and results are recorded in [docs/experiments.md](docs/experiments.md).

Our supervisor also provided an exam-scoring toolkit, in `../command_line_scoring`, which grades complete student submissions sent as PDF files. The pipeline does not use it, because the models' answers are text, one per question, and because the Swiss AI server, where the open models run, rejected PDF files in every test. It takes over one of its ideas: every model reply is validated before it is used.

## How the pipeline works

```text
problemdb/data/<subject>/<exam>/        exam.json, problems/*.json, figures/
   │ exams.py: validate.check_exam, then one item per part that can be graded
   ├────────────────────────────────┐
   ▼                                ▼
question                            grading
(instructions, context, prompt,     (official solution, criteria with their
 points, question figures)           allowed scores, grading notes,
   │                                 solution figures)
   │ solve: models under test,      │
   │ one request per part           │
   ▼                                │
answers/ ───────────────────────────┤
                                    │ grade: Nemotron 3 Super, one request per answer
                                    ▼
                                    grades/
                                    │ report
                                    ▼
                                    _reports/<selection>/
```

Each step is a command of `pipeline.py` that takes one exam folder, a subject folder or the whole data folder of the database, and writes into a results folder, by default `results/` in the repository, which Git ignores. Before anything is sent, every exam goes through the database's own checks (`validate.check_exam`), and an exam with errors stops the command. Only problems marked as reviewed are used, unless `--allow-draft` is given. Every answer and grade is a file of its own, so a command that is run again continues where it stopped, and a broader run later reuses what is already there.

`solve` sends each part to each model under test in its own request, with the exam's instructions, the problem's introduction, the question and its points, and with `--images` also the question's figures. `grade` sends the grader the same question together with the official solution, the exam's grading notes, the rubric criteria with the scores each may receive, and the answer, and the grader replies with the score and a reason for every criterion. `report` adds up the points per grader, model and run, and per type of answer (derivation, explanation, choice, drawing). The filters `--type`, `--exclude-type`, `--no-figures`, `--no-solution-figures` and `--language` choose the parts in all three commands, and `--parallel` sends several requests at the same time. To check the grader, `view` writes a page with one model's answers to one exam next to the questions and official solutions, with the formulas rendered in the browser, so that a person can grade the answers by hand and compare with the graders' points. Each command is described in [docs/steps.md](docs/steps.md).

## Main decisions

**Reading the database directly.** The pipeline builds its items from Théo's files each time it runs, instead of from an exported copy. Every field of the database (answer type, figures, language, review status) can then be used to choose the parts, one run can cover several exams, and the database's checks are the only ones. Only `exams.py` imports the database's code.

**What a model under test sees.** The database builds the solver's view of each part from explicit lists of the fields a solver may see: the course, the exam's instructions, the problem's introduction, the question, its points and the question's figures. `solve` takes everything it sends from that view, and a test checks that marker words placed in a solution, a rubric criterion and the grading notes never appear in a request.

**Fingerprints instead of a frozen copy.** Without a copy, a correction in the database could silently change the meaning of earlier results. Each answer therefore records a fingerprint (hash) of what the model under test saw, and each grade a fingerprint of what the grader saw and of the answer it graded. `grade` skips answers to questions that have changed since, and `report` leaves out grades whose answer, solution or rubric has changed, and counts them. A fixed version of the whole database can be downloaded with `hf_sync.py fetch`.

**Scores allowed per criterion.** Each criterion lists the scores it may receive, by default every multiple of 0.5 up to its points, or for example only 0 and 2 for an all-or-nothing step. The grader sees these lists, and a reply that awards any other score is sent back.

**Figures only on request.** Nemotron 3 Super and GLM-5.3 do not read images, so figures are sent only with `--images`, to models that read them. Without it, `solve` says how many parts have figures the models will not see, and `grade` leaves out the parts whose official solution has figures, since a grade without them would be a guess.

**Nemotron 3 Super as grader.** The grader sees the solutions, so it has to be a model run by CSCS or by EPFL's RCP (see below). It should also not be a model under test, which could favour its own answers. GLM-5.3 and Nemotron 3 Super both meet these conditions and both found all the mistakes planted in an invented exam, but on the real answers of the pilot GLM reasoned about ten times as long, with about 6,500 tokens per answer against 630. Nemotron is therefore the grader, and GLM is kept as a second grader for a sample. The server makes the grader's replies follow a JSON schema, and the pipeline checks the score of every criterion before it accepts a grade.

**Reports on a selection.** The share of points in a report refers to the parts that were selected, and it is given only when every one of them has a valid grade, since a share of an incomplete grading would look like a low score. Each report records its filters and the parts it covers, and says whether it covers whole exams.

## Data protection

The project's rules forbid sending solutions and rubrics to closed-model APIs, and keep exams, solutions and results out of public repositories, chats and other cloud tools. The exams are kept in a private Hugging Face dataset and pulled into `problemdb/data`, which Git ignores. Answers, grades, reports and logs go to `results/`, which Git ignores as well; only the summary scores and charts of a baseline are added to the documentation, which holds no exam text. The Swiss AI key stays outside the repository, in `~/dslab-private/.env`. `grade`, the only step that sends solutions and rubrics, refuses any model whose name starts with neither `CSCS-Inference/` nor `RCP-AIaaS/`, the models run by CSCS and by EPFL's RCP, unless it is served on this computer (localhost), such as by Ollama; other models may at most receive questions. The commands never print exam text, but `grade` and `report` print points, which are results and stay private.

I wrote the pipeline with [Claude Code](https://claude.com/claude-code), which counts as a closed-model API in this project and therefore never saw an exam. It wrote and tested the code on invented exams. Of the real exams it sees only console output and result files without exam text: IDs, counts, times and scores.

## Results so far

**First run over the database.** On the night of 23 October, eight models answered every part of the eleven exams twice, gpt-oss-120b only the parts without figures, and Nemotron 3 Super graded the answers; the problems were still drafts. On the parts without figures, which every model answered, the four strongest models (DeepSeek V4.1 Flash, Qwen 3.6, Kimi K2.7 and GLM-5.3 Flash) could not be told apart within the intervals of the bootstrap, followed by gpt-oss-120b, Gemma 4 and the two Apertus models with clear gaps. On the whole database, two limits shaped the results as much as the models did: three reasoning models used up the token limit before writing any answer on many long derivations with figures, and Kimi reached the server's ten-minute limit on many parts of the engineering exams. The scores, charts and conclusions of this baseline are in [docs/baseline-v1.md](docs/baseline-v1.md).

The results below come from the pilot on the AML exam and from an invented exam.

**Grading.** On the invented exam, GLM-5.3 and Nemotron 3 Super gave the answers with planted mistakes the expected 5 of 8 points and full marks to an answer that corrects its own mistake. GLM-5.3 first gave 2.5 of 3 points to an answer by Apertus 70B that reached the correct result through a wrong derivative, and 1.5 once the grading prompt required every step to follow from the answer's own work. On Gemma 4's 31 answers to the AML exam, GLM-5.3 agreed with Nemotron within half a point on 30.

**Splitting exams.** Before the database existed, Kimi K2.7 Code split the AML exam into 31 items whose points added up to the total on its cover page, and in a comparison on six exams it drafted 92 per cent of each exam's exercises in a usable form on average. These steps are no longer part of the pipeline.

**Toolkit.** The Swiss AI server rejected PDF files for all three models tested, in both of its interfaces, so the toolkit's scorer cannot run there unchanged. The server does enforce a JSON schema, which the grader uses.

The details and dates of these tests are in [docs/experiments.md](docs/experiments.md).

## Limitations and possible improvements

- **Question by question.** A model answering a later part does not see its own answer to an earlier one, which matters when parts build on each other: the grading notes give points for results carried forward from an earlier part, which a model answering each part separately cannot do.
- **Grader checked on one model's answers only.** Partly correct answers are harder to grade than correct ones, so the comparison of the two graders should be repeated on the other models' answers, together with a sample graded by hand.
- **No grader for figures yet.** Parts whose official solution has figures need a grader that reads images. Kimi K2.7 Code reads them, but which model should grade these parts is still open.
- **Rubrics from the converter.** The project expects rubrics from professors and student associations. In the database, the criteria follow the official points scheme where the solution states one, and parts marked `derived` have splits set during the conversion.
- **Drawings described in words.** A part that asks for a drawing is answered in text, following the note that the conversion adds to the exam's instructions, by which a description that fixes every position counts as drawn.
- **No harness yet.** Each model answers once, without tools, retrieval or checking its own work, which is what the project eventually wants to compare.
- **Single runs.** `--runs` repeats each request, but so far every model has answered once, so run-to-run differences are not known yet.

## How to run

The pipeline and the question database share one [uv](https://docs.astral.sh/uv/) environment, set by `pyproject.toml` and `uv.lock` in the repository root: Python 3.12 and the exact versions of the packages both parts need. uv is installed once with its official installer, and every command then runs with `uv run`. The Swiss AI key goes into `~/dslab-private/.env`, copied from `env.example` and edited in a text editor, so that it never appears in the shell history. The tests run offline on the invented exam in `examples/`.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
cd exam_pipeline
uv sync
uv run pytest -q
mkdir -p ~/dslab-private && chmod 700 ~/dslab-private
cp env.example ~/dslab-private/.env && chmod 600 ~/dslab-private/.env
```

The exams are pulled from the private Hugging Face dataset into `problemdb/data`, after setting up `problemdb/.env` as described in the [database's README](problemdb/README.md). Each team member uses their own Swiss AI key and Hugging Face token.

```bash
uv run python problemdb/scripts/hf_sync.py pull
E=problemdb/data/hydrology/2019_hs
G=CSCS-Inference/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16
M=CSCS-Inference/google/gemma-4-31B-it
uv run python pipeline.py solve $E --models $M,CSCS-Inference/swiss-ai/Apertus-70B-Instruct-2509
uv run python pipeline.py grade $E --model $G
uv run python pipeline.py report $E
uv run python pipeline.py view $E --solver $M
```

The same commands accept a subject folder or the whole data folder, and the filters choose the parts. For example, the parts without figures of every exam:

```bash
uv run python pipeline.py solve problemdb/data --models $M --no-figures
uv run python pipeline.py grade problemdb/data --model $G --no-figures
uv run python pipeline.py report problemdb/data --no-figures
```

`uv run python analysis.py results/_reports/<report>` draws the charts of a report and computes its statistics, as described in [docs/steps.md](docs/steps.md#charts-and-statistics), and `uv run python graders.py results/_reports/<report>` compares the graders when several graded the same answers ([docs/steps.md](docs/steps.md#comparing-graders)). `caffeinate -is` before a command keeps the Mac awake during a long run, as long as it is plugged in and its lid stays open. The scripts of whole benchmark runs are kept in `runs/`, so that each run can be repeated exactly; the first, over all exams of the database, is started from the repository with `caffeinate -is zsh runs/2026-10-23_night.sh`. The options of each command, the helper commands and the use of local models in Ollama are described in [docs/steps.md](docs/steps.md).

## Repository structure

```
pipeline.py               the steps solve, grade and report, one cmd_<command> function each, and the command line
exams.py                  the exams of the question database: checks, items, filters and report names
analysis.py               charts and bootstrap statistics of a report, with matplotlib
graders.py                agreement, bias and costs of several graders of the same answers
tools.py                  the helper commands models, vision, probe and view
common.py                 helpers shared by these: results folder, file names, JSON and CSV files, cleaning up
                          model replies
exam_items.py             the shape of an item and of each data file as TypedDicts, the grader's reply format and
                          its check
prompts.py                instructions for the models under test and the grader
llm.py                    connection to the server, and fake models for the tests
images.py                 figures as data URLs, and the generated pictures and PDFs for vision and probe
docs/steps.md             each command in detail
docs/experiments.md       the tests of 11 to 24 October 2026 and their results
docs/baseline-v1.md       the first baseline over the question database: setup, scores, conclusions, next steps
docs/figures/             charts of the first baseline and of the comparison of decomposers
examples/                 an invented exam in the database's format, and hand-written answers to it
tests/test_pipeline.py    offline tests
runs/                     the scripts of benchmark runs, with their models and settings
results/                  answers, grades, reports and logs (ignored by Git)
problemdb/                the question database: format, conversion rules, checks and sync with Hugging Face,
                          with its own README and tests
env.example, ollama.env   settings for the Swiss AI server and for Ollama
pyproject.toml, uv.lock   the uv environment of both parts: Python version, packages and their exact versions
```
