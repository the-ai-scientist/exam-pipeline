# Exam pipeline: turning an ETH exam into a benchmark for language models

> Pilot · Data Science Lab, ETH Zurich, Fall 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · Python, OpenAI-compatible APIs (Swiss AI platform on CSCS)

In the Data Science Lab project "The AI Scientist", each team builds a benchmark for language models from the past exams of one ETH department. The models answer real exam questions, their answers are graded against the official solutions, and the expected result is a working harness, a leaderboard for the department and evidence of what helped. Before our supervisor had answered our first questions about the setup, I wrote this pipeline to try the whole process on one exam, the Advanced Machine Learning exam of 2024 (AML 2024), which I chose because its official solution states the points of each part.

A first model splits the exam into items, one for each part that has its own points, with the question, the official solution and its points breakdown. I check these items against the exam, the models under test then receive only the questions, and a second model grades each answer step by step against the official breakdown. After decomposition and review, the AML exam consists of 31 items whose points add up to the total on its cover page, and on an invented test exam the grader found all the planted mistakes. The scores of the models on the real exam are not published here, since they are results and stay private.

Our supervisor also provided an exam-scoring toolkit, in `../command_line_scoring`, which grades complete student submissions sent as PDF files. The pipeline does not use it, because the models' answers are text, one per question, and because the Swiss AI server, where the open models run, rejected PDF files in every test. It reuses the toolkit's Python environment and some of its ideas: every model reply is validated before it is used, and nothing is graded before a person has approved the items.

The question database built by my teammate Théo Le Fur is in [`problemdb/`](problemdb/README.md). It stores each exam as JSON files in a fixed format, converted by the rules in [CONVENTIONS.md](problemdb/CONVENTIONS.md), checks them, records whether each problem has been reviewed and keeps the data in a private Hugging Face dataset. Its export writes a workspace that this pipeline's `check` reads. It started as a separate repository and was merged into this one with its history, so that both parts can be changed and tested together.

## How the pipeline works

```text
exam PDF
   │ extract: text and page images
   ▼
extracted.txt, pages/
   │ outline: the exercises with their pages and points
   ▼
outline.txt
   │ decompose: Kimi K2.7 Code, one request per exercise
   ▼
items.draft.txt
   │ review: a person, against the exam
   ▼
items.txt
   │ check
   ├──────────────────────────────┐
   ▼                              ▼
questions.json                    items.json
(questions only)                  (with solutions and rubrics)
   │ solve: models under test,    │
   │ one request per question     │
   ▼                              │
answers/ ─────────────────────────┤
                                  │ grade: Nemotron 3 Super, one request per answer
                                  ▼
                                  grades/
                                  │ report
                                  ▼
                                  report_summary.csv
```

Each step is a command of `pipeline.py` that reads and writes files in an exam workspace in `~/dslab-private`, so the pipeline can be stopped after any step, a file checked or corrected, and the run continued. `extract` reads the text of the exam PDF and renders each page as an image. `outline` gives the text to a model, which lists the exercises with their pages and points, and a person compares this short list with the exam. `decompose` then sends the page images of one exercise at a time to the decomposer, which writes one item per part: the introduction of the problem (context), the question, the official solution, and a rubric with one line per step of the points breakdown. A person compares this draft with the exam and saves the corrected version as `items.txt`, following [docs/review.md](docs/review.md).

`check` validates the items and splits them into two files: `questions.json`, the only file the models under test receive, and `items.json`, which only the grader reads. `solve` sends each question to each model under test in its own request, `grade` asks the grader to award points for every rubric step of each answer, and `report` adds up the points. To check the grader, `view` writes a page with one model's answers, their questions and the official solutions, where the formulas are rendered in the browser, so that a person can grade the answers by hand and then compare with the graders' points. Each command is described in detail in [docs/steps.md](docs/steps.md), which also maps every step to the functions and files that carry it out.

## Main decisions

**One exercise per request.** When the whole 33-page exam was sent in one request, GLM-5.3 used its entire token limit on reasoning and notes without writing any item. With one exercise per request, each request stays short, and each model's draft of each exercise is kept, so that two models' drafts can be compared exercise by exercise.

**Kimi K2.7 Code with page images as decomposer.** The first decomposer, Gemma 4 31B, merged the parts of one exercise, so that its draft came to 99 of the 100 points, and it could not use page images because it only sees the first image of a request. Kimi K2.7 Code split that exercise correctly both from the extracted text and from the page images. In my review, its draft from the images was the more faithful one, although it took about twice as many tokens as the draft from the text. A comparison of decomposers on six exams in October, with each model run once, supported the choice: from the page images, Kimi drafted 95 of 108 exercises in a usable form, against 84 for Gemma 4 from the extracted text and almost none for the Apertus models.

**Review by a person, with the cover total as a check.** Every draft so far needed corrections, and some errors, such as part of a solution copied into a question, can only be found by comparing with the exam. A decomposer can also get the points wrong without any item becoming inconsistent, so `check` requires the exam's total from the cover page. This is how the merged exercise was found.

**Items as plain text.** The drafts contain LaTeX, whose backslashes break JSON without any error (`\f` in `\frac` is a JSON escape), and they have to be edited by hand, so the items are written in a simple text format that `check` converts to JSON.

**Questions only for the models under test.** The questions are written to a separate file, and `solve` refuses to run if that file contains any other field, so the solutions cannot reach the models under test by mistake. Each question is sent in its own request, together with the introduction of its problem, which also makes it possible to score each part on its own.

**Nemotron 3 Super as grader.** The grader sees the solutions, so it has to be a model run by CSCS (see below). It should also be neither a model under test, which could favour its own answers, nor the decomposer, which could repeat its own misreadings of the exam. GLM-5.3 and Nemotron 3 Super both meet these conditions, and both found all the mistakes planted in the invented exam, where Nemotron matched every expected step. On the real answers, however, GLM reasoned about ten times as long as Nemotron, with about 6,500 tokens per answer against 630, which would have meant around five hours for the 93 answers instead of about ten minutes. Nemotron is therefore the grader, and GLM is kept as a second grader for a sample. The server makes the grader's replies follow a JSON schema, and the pipeline checks the points of every step before it accepts a grade.

## Data protection

The project's rules forbid sending solutions and rubrics to closed-model APIs, and keep exams, solutions and results out of public repositories, chats and other cloud tools. Real exams and results therefore stay in `~/dslab-private`, outside the folders synced to iCloud, and the pipeline refuses workspaces in Documents or Desktop. The steps that send solutions and rubrics, `outline`, `decompose` and `grade`, refuse any model whose name does not start with `CSCS-Inference/`, which CSCS runs itself, unless it is served on this computer (localhost), such as by Ollama; other models may at most receive questions. The commands never print exam text, but `grade` and `report` print points, which are results and stay private.

I wrote the pipeline with [Claude Code](https://claude.com/claude-code), which counts as a closed-model API in this project and therefore never saw the exam. It wrote and tested the code on the invented exam, and I ran every command on the real exam myself, sharing with it only console output without exam text or scores.

## Results so far

**Decomposition.** After decomposition by Kimi and review, the AML exam consists of 31 items whose points add up to the total on the cover page. The decomposer's own review flags did not show which items were doubtful, while the differences from a second model's draft did.

**Exercises.** On the AML exam, `outline` found the ten exercises with the page ranges I had chosen by hand and points that add up to the cover total. On the multiple-choice Lineare Algebra exam of 2023, it found the exam's five exercises, where I had split it by hand into 20 separate exercises.

**Comparing decomposers.** In a comparison of models in the decomposer's role, on how well they prepare six exams rather than how well they answer them, Kimi K2.7 Code with page images had the highest mean share of usable exercises per exam (92 per cent), and Gemma 4 31B from the extracted text came second (82 per cent) with a seventh of the tokens. For the outline, GLM-5.3 was the most accurate, and the Apertus models were not usable for either step.

**Grading.** On the invented exam, GLM-5.3 and Nemotron 3 Super gave the answers with planted mistakes the expected 5 of 8 points and full marks to an answer that corrects its own mistake. GLM-5.3 first gave 2.5 of 3 points to an answer by Apertus 70B that reached the correct result through a wrong derivative, and 1.5 once the grading prompt required every step to follow from the answer's own work. On a planted answer with a wrong derivative, the two graders differed by half a point, because the rubric line did not say whether the derivative had to be correct.

**Toolkit.** The Swiss AI server rejected PDF files for all three models tested, in both of its interfaces, so the toolkit's scorer cannot run there unchanged. The server does enforce a JSON schema, which the grader now uses.

The details and dates of these tests are in [docs/experiments.md](docs/experiments.md).

## Limitations and possible improvements

- **Question by question.** A model answering a later part does not see its own answer to an earlier one, which matters when parts build on each other. Whether whole exams should be sent instead is one of our open questions for the supervisor.
- **Grader checked on one model's answers only.** On Gemma's 31 answers, GLM-5.3 agreed with Nemotron 3 Super within half a point on 30, and a first look by hand found the grading accurate. Partly correct answers are harder to grade than correct ones, so the comparison should be repeated on the other models' answers, together with a sample graded by hand systematically.
- **Rubrics drafted by a model.** The project expects rubrics from professors and student associations, while here a model drafts them from the official solution and a person checks them. Whether this is acceptable is another open question.
- **Exercise points checked only when decomposing.** When `outline.txt` gives the points of each exercise, `decompose` reports exercises whose items add up to a different number, but `check` compares only the exam's total, so a mistake made during the review shows up only there.
- **Statement and solution on the same pages.** Each exercise is one range of pages, so exams whose solutions all follow the questions, or come in a separate PDF, cannot be decomposed yet.
- **Outline from the text only.** `outline` reads the extracted text, so it refuses scanned exams, whose exercises have to be given by hand with `--part`.
- **Points in halves only.** Every rubric step accepts any multiple of 0.5 up to its maximum, so a grading scale with fixed levels can only be described in words. The toolkit lets each criterion list its allowed points, which the pipeline could adopt.
- **Figures in words.** The models under test receive text only, so a question that needs a figure depends on the decomposer's description of it.
- **No harness yet.** Each model answers once, without tools, retrieval or checking its own work, which is what the project eventually wants to compare.
- **Single runs and model-made references.** The comparison of decomposers ran each model once, and Kimi gave different outlines of the same exam in two runs a few hours apart, so small differences between models are uncertain. Its references were made by correcting Kimi's output, which favours Kimi on the measures that do not come from the exam itself.
- **Placeholder grade.** The 1–6 grade in the report maps the share of points linearly and does not follow any course's grading scale.

## How to run

The pipeline and the question database share one [uv](https://docs.astral.sh/uv/) environment, set by `pyproject.toml` and `uv.lock` in the repository root: Python 3.12 and the exact versions of the packages both parts need. uv is installed once with its official installer, and every command then runs with `uv run`. The Swiss AI key goes into `~/dslab-private/.env`, copied from `env.example` and edited in a text editor, so that it never appears in the shell history. The unit tests run offline on the invented exam.

The repository contains no real exam data. Each team member uses their own Swiss AI key, puts the exam PDF into `~/dslab-private/sources/<course>/<year>/`, and gives each exam its own workspace there, for example `~/dslab-private/aml_2024`.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
cd exam_pipeline
uv sync
uv run pytest -q
mkdir -p ~/dslab-private && chmod 700 ~/dslab-private
cp env.example ~/dslab-private/.env && chmod 600 ~/dslab-private/.env
```

For one exam, `outline` writes the page range and points of each exercise and the exam's total into `outline.txt`, which `decompose` reads. They can also be given by hand, for example `--part 1=3-5:10 --part 2=6-7:12 --total-points 90`, which replaces the outline.

```bash
A=~/dslab-private/aml_2024
D=CSCS-Inference/moonshotai/Kimi-K2.7-Code
G=CSCS-Inference/nvidia/NVIDIA-Nemotron-3-Super-120B-A12B-BF16
python pipeline.py extract $A --pdf ~/dslab-private/sources/aml/2024/AML2024.pdf --images
python pipeline.py outline $A --model $D
python pipeline.py decompose $A --model $D --images
cp $A/items.draft.txt $A/items.txt
python pipeline.py check $A
python pipeline.py solve $A --course "Advanced Machine Learning" --models CSCS-Inference/swiss-ai/Apertus-70B-Instruct-2509,CSCS-Inference/google/gemma-4-31B-it
python pipeline.py grade $A --model $G
python pipeline.py report $A
python pipeline.py view $A --solver CSCS-Inference/google/gemma-4-31B-it
```

To compare models as decomposer, on `outline` and `decompose`, `decomposer-bench` runs them in parallel on copies of several exams and ranks them, as described in [docs/steps.md](docs/steps.md#comparing-decomposers). `vision --detailed` shows which models read several images per request and can therefore decompose from page images. `caffeinate -is` keeps the Mac awake during a long run, as long as it is plugged in and its lid stays open, and running the same command again continues where it stopped.

```bash
caffeinate -is python pipeline.py decomposer-bench ~/dslab-private/decomposer_bench --exams ~/dslab-private/aml_2024 ~/dslab-private/linalg_2023fs --models $D
```

Between `outline` and `decompose`, the page ranges in `outline.txt` are compared with the exam, and between `decompose` and `check`, `items.txt` is reviewed against the exam as described in [docs/review.md](docs/review.md). The options of each command, the helper commands and the use of local models in Ollama are described in [docs/steps.md](docs/steps.md).

## Repository structure

```
pipeline.py               the main steps, one cmd_<command> function each, and the command line
tools.py                  the helper commands models, drafts, vision, probe and view
bench.py                  the comparison of decomposers: decomposer-bench and decomposer-report
common.py                 helpers shared by these: workspace, file names, JSON and CSV files, cleaning up
                          model replies
exam_items.py             outline and item formats and their checks, the question-only view, the outline and
                          grade schemas and the check of a grade, and the shape of each data file as a TypedDict
prompts.py                instructions for the decomposer, the models under test and the grader
llm.py                    connection to the server, and fake models for the tests
images.py                 page rendering, and the generated pictures and PDFs for vision and probe
figures.py                the charts of decomposer-report, written as SVG without a plotting library
docs/steps.md             each command in detail
docs/review.md            item format and review checklist
docs/experiments.md       the tests of 11 to 22 October 2026 and their results
docs/figures/decomposer/  charts of the comparison of decomposers
examples/synthetic_exam/  invented exam, its reviewed items.txt and the planted answers
tests/test_pipeline.py    offline tests
problemdb/                the question database: format, conversion rules, checks, export into a workspace
                          and sync with Hugging Face, with its own README and tests
env.example, ollama.env   settings for the Swiss AI server and for Ollama
pyproject.toml, uv.lock   the uv environment of both parts: Python version, packages and their exact versions
```
