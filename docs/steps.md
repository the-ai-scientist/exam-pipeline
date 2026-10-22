# How each step works

This document describes the commands of `pipeline.py` in detail. The [README](../README.md) gives the overview and the reasons behind the main choices.

Each step is a command that works on an exam workspace, a folder in `~/dslab-private`. The steps communicate only through files in that folder, so the pipeline can be stopped after any step, a file checked or corrected, and the next step run. Steps that make one request per item skip the items whose output file already exists, so an interrupted run continues where it stopped when the same command is run again, and deleting an output file is the way to request it again. The code of each command is the function `cmd_<command>`: the main steps are in [`pipeline.py`](../pipeline.py), the helper commands in [`tools.py`](../tools.py), the comparison of decomposers in [`bench.py`](../bench.py), and the helpers they share in [`common.py`](../common.py).

## Code map

The diagram follows one exam through the pipeline and shows, for each step, the function that does the work, the instructions sent to the model and the files that are read and written. After `check`, the left branch carries only the questions and is the only part that the models under test receive, while the right branch carries the solutions and rubrics, which only the grader sees.

```text
exam PDF, in ~/dslab-private/sources/<course>/<year>/
  │
  │ extract       cmd_extract: the text with pypdf, the page images with images.render_pages
  ▼
extracted.txt, pages/page_NN.png, source.json
  │
  │ outline       cmd_outline → ask_outline → LLM.chat
  │               one request with the whole text, with OUTLINE_SYSTEM, outline_user and OUTLINE_SCHEMA;
  │               check_outline checks each reply, with up to three attempts
  ▼
outline.txt       one line per exercise, such as 2=5-6:8, compared with the exam by a person
  │
  │ decompose     cmd_decompose → exercise_parts → decompose_by_exercise → ask_decomposer → LLM.chat
  │               one request per exercise (outline.txt or --part), with DECOMPOSE_IMAGES_SYSTEM and exercise_images_user
  │               (DECOMPOSE_SYSTEM and exercise_user without --images); the reply is cleaned by
  │               strip_thinking, strip_fence, drop_notes and items_of_exercise
  ▼
draft_parts/<model>[-images]/exercise_<n>.txt  →  items.draft.txt
  │
  │ review        a person compares the draft with the exam PDF (review.md)
  ▼
items.txt
  │
  │ check         cmd_check: parse_items_text and check_items; nothing is written while a problem remains
  ├──────────────────────────────────┐
  ▼                                  ▼
questions.json                       items.json
question_view: ID, context,          ExamItems: everything, including
question and points only             solutions and rubrics
  │                                  │
  │ solve                            │
  │ cmd_solve → LLM.chat             │
  │ one request per model, run       │
  │ and question, with               │
  │ SOLVE_SYSTEM and solve_user      │
  ▼                                  │
answers/<model>/run<k>/<item>.json   │
(AnswerFile)                         │
  └─────────────────┬────────────────┘
                    │ grade      cmd_grade → ask_grader → LLM.chat
                    │            one request per answer, with GRADE_SYSTEM, grade_user and GRADE_SCHEMA;
                    │            check_grade checks each reply, with up to three attempts
                    ▼
grades/<grader>/<model>/run<k>/<item>.json (GradeFile)
                    │
                    │ report     cmd_report: the points added up per grader, model and run
                    ▼
report_items.csv, report_summary.csv
```

All model requests go through `LLM.chat` in [`llm.py`](../llm.py), which reads the server address and the key from the `.env` file and receives the reply as a stream. The instructions for the three roles are in [`prompts.py`](../prompts.py), and the item format, its checks and the check of the grader's replies are in [`exam_items.py`](../exam_items.py). The helper commands in `tools.py` and `bench.py` are not part of this sequence: `models`, `vision` and `probe` test the server and the models with generated images and PDFs, `drafts` compares the exercise drafts of two models, `view` writes the answers of one model as a web page for grading by hand, and `decomposer-bench` and `decomposer-report` compare models in the decomposer's role, on `outline` and `decompose` (see [Comparing decomposers](#comparing-decomposers)).

## Workspace

```
<workspace>/
  source.json                                  path and checksum of the exam PDF (extract)
  extracted.txt                                text of each page, after a marker line (extract)
  pages/page_01.png …                          page images (extract --images)
  outline.txt                                  the exercises with their pages and points (outline)
  outline.json                                 what the outline cost: requests, tokens, seconds (outline)
  outline.failed.txt                           the last reply, if it contained no outline (outline)
  draft_parts/<model>[-images]/exercise_<n>.txt   each exercise's draft (decompose)
  draft_parts/<model>[-images]/exercise_<n>.json  its pages, and what drafting it cost over all runs (decompose)
  items.draft.txt                              the combined draft (decompose)
  items.txt                                    the reviewed items, written by a person
  items.json                                   everything, for the grader (check)
  questions.json                               the questions only, for the models under test (check)
  answers/<model>/run<k>/<item>.json           one answer per file (solve)
  grades/<grader>/<model>/run<k>/<item>.json   one grade per file (grade)
  report_items.csv, report_summary.csv         the totals (report)
  view/<model>-run<k>.html                     one model's answers with rendered formulas (view)
```

The fields of `items.json`, `questions.json` and of each answer and grade file are defined as TypedDicts in [`exam_items.py`](../exam_items.py) (`ExamItems`, `QuestionView`, `AnswerFile` and `GradeFile`). The code is type-annotated and passes Pylance's basic type checking, which VS Code can show while editing.

## 1. Extract

`extract` reads the text of each page of the exam PDF with pypdf and writes it to `extracted.txt`, with a marker line before each page. It also writes `source.json` with the path and checksum of the PDF. Pages with almost no text are reported, because they are either blank sheets or scanned images, which text extraction cannot read. With `--images`, it also renders each page as a PNG file into `pages/` with pypdfium2, the PDF engine of Chrome, at 150 dpi unless `--dpi` says otherwise.

## 2. Outline

`outline` finds the exercises of the exam, so that their pages do not have to be read off the PDF before `decompose`. It sends the whole of `extracted.txt` to a model in one request, with `OUTLINE_SYSTEM` in [`prompts.py`](../prompts.py) as instructions, and asks for the label, the first and last page and the points of each exercise, and for the exam's total. Sending the whole exam works here, unlike in `decompose`, because the reply is a short list rather than the items themselves. The text contains the official solutions, so the model has to be one run by CSCS. The page numbers are those of the marker lines in `extracted.txt`, which count the pages of the PDF and can differ from the numbers printed on the pages, for example when the cover page has none.

The reply is JSON whose shape the server enforces (`OUTLINE_SCHEMA` in [`exam_items.py`](../exam_items.py); `--no-schema` leaves it out), and `check_outline` checks its content: the labels must be unique and short, such as 3, A1 or IV, with at most six letters, digits or dots, every page range must lie within the exam, the exercises must follow each other in order, and when the exam states both, the points of the exercises must add up to the total. A reply with problems is sent back to the model together with the list of problems, for up to three attempts (`--attempts`).

The result is written to `outline.txt`, with one line per exercise in the syntax of `--part` and the exercise's points after a colon, or without them if the exam gives none:

```
total_points: 60
1=2-4:12
2=5-6:8
```

If problems remain after the last attempt, the file is still written and the problems are listed, so that a person can correct it; `decompose` refuses an `outline.txt` that still has problems. If no reply lists any exercise, the last reply is kept as `outline.failed.txt`. On the console, a label or page that fails the checks is shown only as `#1` or `?`, because a model may have written exam text into it; the file keeps it for correction. Once the outline passes its checks, the command also lists the pages with text that belong to no exercise: those before the first exercise other than the cover, which should hold only instructions, and those after it, which are either formula sheets and appendices or an exercise that the model missed.

The model reads only the text, which gives the headings, points and page numbers exactly and keeps the request small. A page that holds only a picture therefore looks empty to it. This matters less than it seems, because `decompose` reads the page images of each exercise's whole range, so a figure is lost only if its page lies outside every range. `outline` therefore also lists the pages with almost no text that lie between the exercises or right after the last one and belong to none, so that a person can add a page with a figure to its exercise. An exam in which most pages have no text is probably scanned, and `outline` refuses it instead of letting the model guess; its exercises have to be given with `--part`. Comparing `outline.txt` with the exam takes a minute and is worth doing before `decompose`, since a wrong page range leads to a wrong draft. The format cannot describe an exercise whose solution is on different pages from its statement, as in exams whose solutions all follow the questions.

## 3. Decompose

`decompose` asks a model to split the exam into items, one for each part that has its own points. Each item has a context (the introduction of the problem it belongs to), the question as the students saw it, the official solution, and a rubric with one line per step of the official points breakdown, in the form `points | what the answer must contain`. The instructions are `DECOMPOSE_SYSTEM` and `DECOMPOSE_IMAGES_SYSTEM` in [`prompts.py`](../prompts.py), and the format is described in [review.md](review.md).

The exercises and their pages come from `outline.txt` or from `--part`, which is given once for each exercise and replaces the outline. Both are checked with `check_outline` before any request, so that duplicate labels, pages outside the exam or points that do not add up to `--total-points` stop the command: with `--part 2=6-7`, one request contains only pages 6 and 7 and asks only for exercise 2. Neighbouring exercises may share a page, and models do not always respect the instruction, so only items whose ID starts with the exercise's label are kept (`items_of_exercise`): for exercise 1 that means `1`, `1a` or `1.b`, but not `2a` or `10`. When the outline or `--part` gives an exercise's points, as in `--part 2=6-7:8`, `decompose` reports every exercise whose items add up to a different number, which shows a merged or dropped part right after decomposing and in which exercise it is. With `--images`, the request contains the page images instead of the extracted text, which keeps formulas, tables and figures as the students saw them but needs a model that reads several images per request (see `vision` below); `extracted.txt` is then not used. There is no mode that sends the whole exam in one request, because on the 33-page AML exam GLM-5.3 used its entire token limit that way without writing any item.

Each exercise's items are saved in `draft_parts/<model>/`, or `draft_parts/<model>-images/` in image mode, so that two models' drafts of the same exercise can be compared, and running the command again only requests the exercises that are still missing. A reply that ends without any item, or that stops before the model is done, is requested once more (`--attempts`), unless it was cut off at the token limit, where a second request would cost as much for probably the same result. A reply that stopped early is never saved, so a later run cannot reuse half a draft. `exercise_<n>.json` records the pages each draft was made from, so when an exercise's pages have been corrected in the outline since, its draft is requested again instead of reused. A reply without any item is kept as `exercise_<n>.failed.txt`, and the command reports how many of its lines are distinct, which shows whether the model got stuck repeating itself.

Notes that a model writes before the draft are removed (`drop_notes`), and the items of all exercises are combined into `items.draft.txt`, which is checked straight away. `--total-points` writes the exam's total from the cover page into the draft, so that the check can compare it with the sum of the items; without it, the total in `outline.txt` is used. `--force` replaces an existing `items.draft.txt`. `--no-thinking` asks the server to switch the model's reasoning off where its chat template supports it; GLM-5.3 accepts it but then writes planning notes into the reply, which is one reason for `drop_notes`.

The format is plain text rather than JSON for two reasons: LaTeX backslashes break JSON without any error (`\f` in `\frac` is a JSON escape), and the draft has to be corrected by hand.

## 4. Review

A person compares `items.draft.txt` with the exam, corrects it and saves the result as `items.txt`. What to check is described in [review.md](review.md).

## 5. Check

`check` parses `items.txt` (`parse_items_text` in [`exam_items.py`](../exam_items.py)) and validates it with `check_items`. The rubric points of each item must add up to its maximum, no context may repeat its question, no item may still be marked `needs_review`, no item may contain characters from writing systems that do not occur in ETH exams (an Arabic letter inside an English word was one of Gemma's glitches), and the items must add up to `total_points`. The total is required because it is the only check that is independent of the decomposer: when a model drops or merges a part together with its points, each item stays consistent with itself, and only the difference to the total on the cover page shows it.

When nothing is left to fix, `check` writes `items.json`, with everything, and `questions.json`, with only the ID, context, question and points of each item (`question_view`). From this point on, the solutions travel only in `items.json`.

## 6. Solve

`solve` reads `questions.json` and refuses to run if the file contains any other field. For each model, each run (`--runs`) and each question it sends one request, with `SOLVE_SYSTEM` as instructions and the context, question and points as the message (`solve_user`). The answer is saved in `answers/<model>/run<k>/<item>.json` together with the raw reply and the settings used: temperature, token limit, prompt version, time taken and tokens. An answer cut off at `--max-tokens` (8,000 by default) is saved and reported as cut off, so it has to be deleted to be requested again with a higher limit.

## 7. Grade

`grade` goes through every answer file, looks up its item in `items.json`, and sends one request per answer to the grader, with `GRADE_SYSTEM` as instructions and the context, question, official solution, rubric and answer as the message (`grade_user`). The grader replies with JSON giving the points awarded for each rubric step, with a one-sentence reason.

The request also carries the shape of that JSON as a schema (`GRADE_SCHEMA` in `exam_items.py`), and the server then only lets the grader write JSON of that shape; `--no-schema` leaves it out for servers that do not support it. As in the toolkit, the schema fixes only the fields and their types, because the number of steps and the points allowed differ from item to item. `check_grade` checks those: it rejects a reply with the wrong number of steps, with points outside a step's range or not in halves, or with a total that differs from the sum of the steps. A rejected reply is sent back to the grader with the list of problems, for up to three attempts (`--attempts`).

The accepted grade is saved in `grades/<grader>/<model>/run<k>/<item>.json`, together with the number of attempts, the tokens used and the length of the grader's reasoning. Since grades are filed by grader first, a second grader can grade the same answers in the same workspace, and `--solvers` limits it to the answers of some models, for example to check one model's results. The grader's reasoning counts towards `--max-tokens`, whose default of 16,000 leaves room for it on long answers.

## 8. Report

`report` adds up the points per grader, model under test and run. It writes `report_items.csv`, with one row per graded answer, and `report_summary.csv`, with the total, the percentage and a linear grade from 1 to 6. The linear grade is only a placeholder, since ETH examiners set their own grading scales. When a grader has graded only some of a model's answers, for example as a second grader on a sample, the row is marked as incomplete and has no percentage or grade, because a share of the whole exam would look like a low score.

## Requests

All model calls of the main steps go through `LLM.chat` in [`llm.py`](../llm.py). It sends a list of messages to the server at `API_BASE_URL` with the key `SWISSAI_RESEARCH_API_KEY`, both read from a `.env` file (by default `~/dslab-private/.env`), and receives the reply as a stream of small pieces, so that the timeout applies to silence rather than to the whole reply. While the reply arrives, a progress line shows how many characters of reasoning and of answer have been received. Some models send their reasoning separately from the answer; it is counted but not stored. Reasoning counts towards the token limit of a request. A model that has finished ends its reply with the finish reason `stop`, or `length` at the token limit. A reply that ends in any other way, without a finish reason because the stream stopped in transit, or with one such as `abort` or `error`, which vLLM sends when it stops a reply itself, makes `LLM.chat` raise `IncompleteReply` instead of returning the fragment. Each step treats it like any failed request: `outline`, `decompose` and `grade` ask again, and `solve` leaves the question for its next run. The message gives the seconds since the request was sent and whether the server counted any tokens, which shows whether replies stop after a fixed time.

`outline`, `decompose` and `grade` send the official solutions, so they refuse any model whose name does not start with `CSCS-Inference/`, except a model on this Mac (Ollama) and the fake models of the tests. Outlines and drafts record the version of the preparation prompts (`PREPARE_PROMPT_VERSION` in [`prompts.py`](../prompts.py)), answers and grades the version of the prompts for answering and grading (`PROMPT_VERSION`), so that a change in how exams are prepared does not make answers and grades look incomparable. No temperature is sent unless one is given, so each model runs with the sampling settings recommended for it; at temperature 0, both qwen3 and Gemma got stuck repeating themselves in our tests.

| Step | Content of one request | Model |
|---|---|---|
| outline | the text of the whole exam | a model run by CSCS, such as the decomposer |
| decompose | the page images or the text of one exercise | decomposer |
| solve | one question with its context and points | each model under test |
| grade | one question, its solution and rubric, and one answer | grader |

## Helper commands

`models` lists the models available on the server. Their names start with the provider: only those starting with `CSCS-Inference/` are run by CSCS itself and may receive solutions and rubrics.

`drafts <workspace>` compares the exercise drafts in `draft_parts/` by their structure only: the points of each item and of each rubric step, the review flags, the lengths of context, question and solution, and the number of formulas. Its output contains no exam text, so it can be shared, and differences between two models' drafts show where a review should look first.

`vision` checks which models read images, with a generated picture of a random four-digit number. `vision --detailed` runs five variants per model: the image after the question, the image first, a system message, three images in one request, and one image the size of a page with small digits.

`probe --models <names>` checks whether the server accepts what the toolkit's scorer sends. It makes six requests per model about a random number: one through OpenAI's Responses interface, which the toolkit uses, two with a PDF attached in the toolkit's format, the same two PDFs through the chat interface, and one that requires a JSON schema for the reply. One PDF contains the number as text and the other only as an image, like a scanned page, so the output shows whether a server reads the pages or only extracts their text.

`view <workspace> --solver <model>` writes an HTML page into `view/` with all of one model's answers, each after its context and question, and with the official solution and the rubric folded underneath, so that the answers can be checked by hand. The formulas are rendered in the browser by MathJax, which the page loads from a CDN; only the script is downloaded, and the page itself stays in the workspace. The graders' points and reasons are added only with `--grades`, so that the answers can be checked blind first. The page should be opened in a browser, not in an editor that shares open files with an AI assistant.

`python pipeline.py <command> --help` lists the options of each command.

## Comparing decomposers

`decomposer-bench <folder> --exams <workspace> … --models <names> --text-models <names>` compares models in the decomposer's role, on `outline` and `decompose`. It measures how well a model prepares an exam for the benchmark, not how well it answers one, which is what the benchmark itself measures. It copies what the two steps need from each exam's workspace into `<folder>/<exam>/`: the extracted text, a link to the page images, the exam's own `outline.txt`, and its reviewed `items.txt` as `reference.txt` if it has one. That outline is the reference for every model, so `decomposer-bench` checks it first and refuses an exam whose outline still has problems or whose page images are missing. Both steps send the official solutions, so it also refuses any model that is not run by CSCS, and it checks the names against the server's list, so that a misspelt name stops the run at once rather than failing all night. Each exam's folder is named after its workspace, so two workspaces with the same name are refused. The exams and models of every run are recorded in `bench.json`.

Each model works in its own thread, so the models run in parallel while each model's requests go one after another. A model first outlines every exam in its own folder, `outlines/<model>/`, and then decomposes every exam with `decompose --parts-only`, which keeps the exercise drafts in `draft_parts/<model>[-images]/` without combining them into `items.draft.txt`. The models given with `--models` decompose from the page images, those given with `--text-models` from the extracted text, and those given with `--outline-models` only outline the exams, with one request per exam, which suits models that would take too long to decompose them all. All of them decompose with the exam's own outline, so that a mistake in a model's outline does not count a second time against its drafts. A reply that stops before the model is done is requested again (`--attempts`, three by default), and after all exams a second round (`--passes`) requests what is still missing. A reply cut off at the token limit is not requested again, since a second one would cost as much; its draft is kept, and the report counts it as cut off. Each step is a run of `pipeline.py` whose output goes to `logs/<model>.log`, and running the same command again continues where it stopped. `outline.json` and `exercise_<n>.json` record what each step cost, adding up every run, including those that produced nothing, so that a model that often fails does not look cheap.

`decomposer-report <folder>` scores the models, which `decomposer-bench` also does at the end. For the outline, it gives the share of the reference's exercises that a model found, with exactly the same pages, with pages that cover the reference's, and with the same points; a wider range only costs tokens, while a narrower one loses part of the exercise. A usable line has the right exercise, covering pages and the same points. For `decompose`, an exercise is usable when it was drafted without being cut off, its items add up to the outline's points and `check_items` finds no format problem, and the agreement is the share of the other models (not the same model in its other mode) whose items have the same points in the same order. Every model and exam in `bench.json` counts, so an exercise that a model never drafted counts as missing, and a model that stopped early does not look better than one that finished. Where a reviewed `items.txt` exists, each of its items is given to the exercise with the longest label its ID starts with, so that exercise I does not take the items of II, and the items of each exercise are compared with the model's, aligned by their order so that naming an item 1.1 instead of 1a does not count against a model. The report gives the share of exercises with the same item points, of items with the same rubric steps and the same ID, and the mean similarity of their words, and it says how many reviewed items belong to no exercise of the outline. It prints one table per exam and a ranking for each step, and writes `results/outline.csv`, `decompose.csv` and `decompose_exercises.csv`, which contain names and numbers only. It also draws three charts into `results/`: the usable exercises per exam and model (`decompose.svg`), the usable exercises against the tokens per exercise (`decompose_cost.svg`), and the usable outline lines per exam and model (`outline.svg`). [`figures.py`](../figures.py) writes them as SVG text, without a plotting library, in a light and a dark version that follows the viewer's colour scheme, so that a browser, GitHub and VS Code's Markdown preview show them.

The reference outlines and the reviewed AML items were made by correcting Kimi K2.7 Code's own output. The text similarity, and to a lesser extent the outline measures, therefore favour that model, while the points and pages come from the exam.

## Local models

To use models in Ollama instead of the Swiss AI server, start Ollama with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve` and add `--env ollama.env` before the command. The first tests used `qwen3:8b` this way.

## Tests

`tests/test_pipeline.py` contains 94 offline tests that use fake models and need no key or network. They cover the outline and item formats and their checks, an outline that is asked for again or left for a person to correct, labels that could carry exam text, the pages an outline leaves out and scanned exams, a comparison of two decomposers that is scored, resumed and refused for models not run by CSCS, the question-only view, the grade check and the schema sent with it, the helpers that clean up model replies and name files, grades from two graders in one workspace, loading the `.env` file, the assembly of a streamed reply, the generated images and PDFs with the requests of `probe`, and a run of all steps on the invented exam in `examples/synthetic_exam/`. That exam has three questions worth 8 points, its reviewed `items.txt`, and hand-written answers with planted mistakes whose correct scores are known, so that a real grader can be tested on it as well.
