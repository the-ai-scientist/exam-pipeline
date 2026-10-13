# Exam pipeline: decomposing an exam, letting models answer it and grading the answers

> Pilot · Data Science Lab, ETH Zurich, Fall 2026 · project "The AI Scientist: ETH benchmark & harness for frontier models" · Python, OpenAI-compatible APIs (Swiss AI platform on CSCS, Ollama)

This folder contains a small pipeline that turns one exam into a test for language models. A first model splits the exam into questions with their official solutions and points, the models under test answer the questions, and a second model grades each answer against the official points breakdown. It was written in October 2026 as a pilot on the Advanced Machine Learning exam of 2024 (AML 2024), chosen because its official solution includes the breakdown of points per step.

The pipeline is separate from the exam-scoring toolkit in `../command_line_scoring`, which grades complete student submissions sent as PDFs and is left unchanged. It only reuses the toolkit's Python environment. The toolkit's grader also cannot be used with the Swiss AI server as it is, because the server does not accept PDF files (see the results below). Several design choices, such as sending questions one at a time, are still open questions for the project's supervisor.

## Overview

```text
exam PDF
   │ extract
   ▼
extracted.txt
   │ decompose: model A, one request per exercise
   ▼
items.draft.txt
   │ review: a person, against the exam PDF
   ▼
items.txt
   │ check
   ├──────────────────────────────┐
   ▼                              ▼
questions.json                    items.json
(questions only)                  (with solutions and points)
   │ solve: models under test,    │
   │ one request per question     │
   ▼                              │
answers/ ─────────────────────────┤
                                  │ grade: model B, one request per answer
                                  ▼
                                  grades/
                                  │ report
                                  ▼
                                  report_items.csv, report_summary.csv
```

After `check`, the exam exists in two versions. The left one holds only the questions and is the only file the models under test receive. The right one also holds the solutions and points, and only the grader reads it.

## How it works

Each step is a command of `pipeline.py` that works on an exam workspace, a folder in `~/dslab-private`. The steps communicate only through files in that folder, so the pipeline can be stopped after any step, a file checked or corrected, and the next step run. The code of each command is the function `cmd_<command>` in [`pipeline.py`](pipeline.py).

**1. Extract.** `cmd_extract` reads the text of each page of the exam PDF with pypdf and writes it to `extracted.txt`, with a marker line before each page. It also writes `source.json` with the path and checksum of the PDF. Pages with almost no text are reported, because they are either blank or scanned images, which this step cannot read. With `--images`, it also renders each page as a PNG file into `pages/`, using pypdfium2 (the PDF engine of Chrome).

**2. Decompose.** `cmd_decompose` sends `extracted.txt` to one model, with the instructions `DECOMPOSE_SYSTEM` from [`prompts.py`](prompts.py). Sending the whole exam in a single request did not work on the 33-page AML exam: GLM-5.3 filled its token limit, first with reasoning and then with notes, before writing any item. With `--part 2=5-9`, a request contains only the pages of exercise 2 and asks only for that exercise's items, so neighbouring exercises may share a page. Models do not always respect this, so only items whose ID starts with the exercise's label are kept (`items_of_exercise`); for exercise 1 that means `1`, `1a` or `1.b`, but not `2a` or `10`. A reply that ends without any item is requested a second time (`--attempts`), unless it was cut off at the token limit, where a second request would cost as much for probably the same result. The items of each exercise are kept in `draft_parts/<model>/`, so that two models' drafts of the same exercise can be compared, and running the command again only requests the exercises that are still missing. A reply without any item is kept as `exercise_<n>.failed.txt`, and the command reports how many of its lines are distinct, which shows whether the model got stuck repeating itself.

The extracted text loses the structure of formulas, figures and tables, which the decomposer then has to rebuild. With `--images`, `decompose` sends the page images of each exercise instead (`DECOMPOSE_IMAGES_SYSTEM`), so that the model reads the pages as the students saw them. This needs a model that reads images. The `vision` command checks this with a generated picture of a number: on 12 October 2026, Gemma 4 31B, Kimi K2.7 Code and the four Apertus v1.5 models read it correctly, while GLM-5.2, GLM-5.3, Nemotron 3 Super and the Apertus 2509 models do not accept images. Drafts from page images are kept separately, in `draft_parts/<model>-images/`. On the AML exam, however, Gemma answered requests with three page images without producing any item, as if it had not received them. `vision --detailed` narrows down the cause with five generated requests per model: the original check, then the image placed before the question, a system message, three images in one request, and one image the size of a page with small digits. The model returns one item for each part of the exam that has its own points. Each item has a context (the introduction of the problem it belongs to), the question as the students saw it, the official solution, and a rubric with one line per step in the form `points | what the answer must contain`. Notes that the model sometimes writes before the draft are removed (`drop_notes`), and the reply is saved as `items.draft.txt` and checked straight away. The format is plain text rather than JSON for two reasons: LaTeX backslashes break JSON without any error (`\f` in `\frac` is a JSON escape), and the draft has to be corrected by hand.

**3. Review.** A person compares `items.draft.txt` with the exam PDF and saves the corrected version as `items.txt`. This step covers what no code can check: that no part of a solution has leaked into a question or context, that the formulas match the PDF, and that every rubric line states exactly what earns its points.

**4. Check.** `cmd_check` parses `items.txt` (`parse_items_text` in [`exam_items.py`](exam_items.py)) and validates it with `check_items`: the rubric points of each item add up to its maximum, no context repeats its question, no item is still marked `needs_review`, no item contains characters from writing systems that do not occur in ETH exams (an Arabic letter inside an English word was one of Gemma's glitches), and the items add up to `total_points`. The total is required, because it is the only check that is independent of the decomposer: when a model drops a rubric step together with its points, the item stays consistent with itself, and only the difference to the total printed on the exam's cover page shows it. In exercise mode, `decompose --total-points` writes that total into the draft. It then writes `items.json`, with everything, and `questions.json`, with only the ID, context, question and points of each item (`question_view`). From this point on, the solutions travel only in `items.json`.

**5. Solve.** `cmd_solve` reads `questions.json` and refuses to run if the file contains any other field. For each model, each run and each question it sends one request, with `SOLVE_SYSTEM` as instructions and the context, question and points as the message (`solve_user`). The answer is saved in `answers/<model>/run<k>/<item>.json` together with the raw reply and the settings used: temperature, token limit, prompt version, time taken and tokens. Answers that already exist are skipped, so an interrupted run continues where it stopped when the same command is run again.

**6. Grade.** `cmd_grade` goes through every answer file, looks up its item in `items.json`, and sends one request per answer to the grader, with `GRADE_SYSTEM` as instructions and the context, question, official solution, rubric and answer as the message (`grade_user`). The grader replies with JSON giving the points awarded for each rubric step, with a one-sentence reason. `check_grade` in `exam_items.py` rejects a reply with the wrong number of steps, with points outside a step's range or not in halves, or with a total that differs from the sum of the steps. A rejected reply is sent back to the grader with the list of problems, for up to three attempts (`ask_grader`). The accepted grade is saved in `grades/<model>/run<k>/<item>.json`.

**7. Report.** `cmd_report` adds up the points per model and run. It writes `report_items.csv`, with one row per graded answer, and `report_summary.csv`, with the total, the percentage and a linear grade from 1 to 6. The linear grade is only a placeholder, since ETH examiners set their own grading scales.

**Requests.** All model calls go through `LLM.chat` in [`llm.py`](llm.py). It sends a list of messages to the server at `API_BASE_URL` with the key `SWISSAI_RESEARCH_API_KEY`, both read from a `.env` file, and receives the reply as a stream of small pieces. While the reply arrives, a progress line shows how many characters have been received. Some models send their reasoning separately from the answer; it is counted for the progress line but not stored. Reasoning counts towards the token limit of a request: on the 33-page AML exam, GLM-5.3 used its whole limit of 32,000 tokens reasoning before writing any draft. For this reason `decompose` has a `--no-thinking` option, which asks the server to switch the model's reasoning off where the model's chat template supports it. GLM-5.3 accepts it, but then writes some planning notes into the reply itself, which is why the notes before the draft are removed. The models under test keep their reasoning, since it is part of what is measured. No temperature is sent unless one is given, so each model runs with the sampling settings recommended for it. Each request contains the following:

| Step | Content of one request | Model |
|---|---|---|
| decompose | the pages of one exercise (or the whole exam text) | model A (decomposer) |
| solve | one question with its context and points | each model under test |
| grade | one question, its solution and rubric, and one answer | model B (grader) |

## Data protection

Real exams, solutions, rubrics and results stay in `~/dslab-private`, which is outside the folders synced to iCloud. The pipeline refuses workspaces in Documents or Desktop for that reason. The steps that send solutions and rubrics (decompose and grade) should only use open models run by CSCS on the Swiss AI platform, whose names start with `CSCS-Inference/`, or local models in Ollama. Closed models may at most answer questions in the solve step; whether they are tested at all is still open. The commands print only item IDs, model names, counts and points, never exam text, so their output can be shared, for example with Claude Code, which counts as a closed-model API in this project and never reads the exam files.

## Tests and first results

`tests/test_pipeline.py` contains 46 offline tests that use fake models and need no key or network. They cover the item format and its checks, the question-only view, the grade check, loading the `.env` file, the assembly of a streamed reply, the generated images and PDFs with the requests of `probe`, and a run of all steps on an invented exam. That exam is in `examples/synthetic_exam/`: three questions worth 8 points, its reviewed `items.txt`, and hand-written answers with planted mistakes whose correct scores are known (5 of 8 points, and 1 of 3 for a correct result reached through a wrong derivation).

The first runs on the invented exam, on 11 October 2026, led to several changes. With `qwen3:8b` in Ollama, the decomposer copied the numbers of the prompt's example rubric instead of the exam's points, added a rubric step rewarding LaTeX formatting, and at temperature 0 spent all its tokens reasoning without answering. The example now contains no numbers, formatting steps are forbidden, and no temperature is sent by default. On CSCS, `GLM-5.3` produced a draft practically identical to the reviewed version and, as grader, found all planted mistakes, with every step scored as expected. It did, however, give full marks to a correct result that Apertus 70B had reached through a wrong derivative. After a rule was added to the grading prompt ("a step earns points only if the answer's own work supports it"), that answer went from 2.5 to 1.5 of 3 points, while Gemma 4 31B kept its 8 of 8 and the planted mistakes their 5 of 8.

On the first exercise of the real AML exam, on 12 October, Gemma 4 31B and GLM-5.3 produced the same items with the same points from the extracted text. GLM's rubric lines listed every step of the official derivation and it marked items whose breakdown was unclear for review, but it needed about 23,000 tokens and ten minutes, against about 1,300 tokens and a few seconds for Gemma, whose rubric lines stayed short summaries even when asked for detail. Gemma at temperature 0 is therefore the default decomposer, and the grading prompt tells the grader to use the official solution when a step is described only briefly; with that sentence added, the planted answers received the same points as before.

On 13 October, `probe` showed that the toolkit's scorer cannot run unchanged on the Swiss AI server. Gemma 4 31B, GLM-5.3 and Apertus 70B answered text requests through the Responses interface, which the toolkit uses, but the server rejected every PDF, through both interfaces, with a message that the content types `input_file` and `file` are not supported and that it accepts images and audio instead. The message comes from the server software before a model sees the request, so the other models on the server are probably affected too, although only these three were tested. To use the toolkit there, its scorer would have to send rendered page images instead of PDFs. The same run showed that the server enforces a JSON schema: asked for a plain number, all three models replied with the JSON object that the schema required. Reasoning was switched off in that request, so it is not yet known whether the schema also holds when a model reasons first, as the grader does.

## Limitations and open points

- **Question by question.** Solve and grade send one question per request. A model answering part (b) does not see its own answer to part (a), which matters when a later part builds on an earlier result. The context repeats the introduction of the problem, but not earlier results. Whether whole exams should be sent instead is one of the open questions for the supervisor.
- **Text or images.** In text mode, figures and scanned pages are lost and formulas come out garbled, so the decomposer has to rebuild them in LaTeX. Image mode avoids this but depends on how well a model reads a whole page: vision models often shrink large images, which can blur indices and exponents. Which mode gives better drafts has not been measured yet. The models under test always receive text, so a question that needs a figure only works if the figure is described in words.
- **Grader checked on a small invented set.** The planted answers show that the grader can deduct points for clear mistakes, not that it agrees with human examiners on real answers. That needs a sample of real answers graded by hand.
- **One grader per workspace.** Grades are filed by the model that wrote the answer, so grading the same answers with a second grader needs a new workspace.
- **No harness yet.** Each model answers once, without tools, retrieval or checking its own work, which is what the project eventually wants to compare.
- **Placeholder grade.** The linear 1–6 grade in the report does not follow any course's grading scale.

## How to run

The pipeline needs Python 3.10 or newer and the packages in `requirements.txt`. The toolkit's environment works too, with pypdfium2 added for image mode. Real exams and the Swiss AI key belong in a private folder outside any synced or shared location, here `~/dslab-private`. The key goes into `~/dslab-private/.env`, copied from `env.example`, and is never exported in the Terminal, where zsh would save it in its history.

```bash
cd exam_pipeline
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests                                      # offline tests, no key needed

mkdir -p ~/dslab-private && chmod 700 ~/dslab-private
cp env.example ~/dslab-private/.env && chmod 600 ~/dslab-private/.env    # then add the key in TextEdit
python pipeline.py models                                                 # lists the models on the server

A=~/dslab-private/aml_2024
D=CSCS-Inference/google/gemma-4-31B-it                                    # decomposer
G=CSCS-Inference/zai-org/GLM-5.3                                          # grader
python pipeline.py extract $A --pdf ~/dslab-private/sources/aml/2024/AML2024.pdf
python pipeline.py decompose $A --model $D --temperature 0 --part 1=3-5 --part 2=6-7 --total-points 90
python pipeline.py drafts $A                                              # structure of each exercise's draft
cp $A/items.draft.txt $A/items.txt                                        # then correct items.txt against the PDF
python pipeline.py check $A
python pipeline.py solve $A --course "Advanced Machine Learning" \
  --models CSCS-Inference/swiss-ai/Apertus-70B-Instruct-2509,CSCS-Inference/google/gemma-4-31B-it
python pipeline.py grade $A --model $G
python pipeline.py report $A
```

The `--part` values (one per exercise, with its first and last page) and `--total-points` (the total on the exam's cover page) are read from the PDF; the ones above are examples.

`python pipeline.py drafts $A` compares the exercise drafts of different models by their structure only (points per item, points of each rubric step, review flags, lengths and number of formulas), so the comparison can be shared without exam text. `python pipeline.py vision` checks which of the `CSCS-Inference/` models can read an image (it sends a generated picture of a random four-digit number, with no exam content). `python pipeline.py probe --models <names>` checks whether the server accepts what the toolkit's scorer sends. It makes six requests per model about a random number: one through OpenAI's Responses interface, which the toolkit uses, two with a PDF attached in the toolkit's format, the same two PDFs through the chat interface, and one that requires a JSON schema for the reply. One PDF contains the number as text and the other only as an image, like a scanned page, so the output shows whether a server reads the pages or only extracts their text. `python pipeline.py <command> --help` lists the options of a command, such as `--runs` for repeated answers or `--temperature`. To use local models instead, start Ollama with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve` and add `--env ollama.env` before the command.

## Files

```
pipeline.py               the commands, one cmd_<command> function each
exam_items.py             item format, its checks, the question-only view and the grade check
prompts.py                instructions for the decomposer, the models under test and the grader
llm.py                    connection to the server (streaming, progress line) and fake models for tests
images.py                 page rendering (pypdfium2), PNG encoding and the generated pictures and PDFs for vision and probe
env.example               template for ~/dslab-private/.env (Swiss AI platform)
ollama.env                settings for local models in Ollama
examples/synthetic_exam/  invented exam, its reviewed items.txt and the planted answers
tests/test_pipeline.py    offline tests
requirements.txt          Python packages, as compatibility ranges
```
