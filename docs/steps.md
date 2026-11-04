# How each step works

This document describes the commands of `pipeline.py` in detail. The [README](../README.md) gives the overview and the reasons behind the main choices.

Each step takes exam folders of the question database and writes into a results folder, by default `results/` in the repository, which Git ignores (`--results` before the command changes it). Steps that make one request per item skip the items whose output file already exists, so an interrupted run continues where it stopped when the same command is run again, and deleting an output file is the way to request it again. The code of each command is the function `cmd_<command>`: the main steps are in [`pipeline.py`](../pipeline.py), the helper commands in [`tools.py`](../tools.py), the reading of the database in [`exams.py`](../exams.py), and the helpers they share in [`common.py`](../common.py).

## Code map

The diagram follows the exams through the pipeline and shows, for each step, the function that does the work, the instructions sent to the model and the files that are read and written. The left branch carries only what a model under test may see, while the right branch carries the solutions and rubrics, which only the grader sees.

```text
problemdb/data/<subject>/<exam>/: exam.json, problems/<label>.json, figures/
  │
  │ exams.selected_items → load_items → validate.check_exam, items_of_exam, then select (the filters)
  │ one ExamItem per part with something left to grade
  ├──────────────────────────────────┐
  ▼                                  ▼
item["question"]                     item["grading"]
from problemdb.solver_view:          the official solution, the exam's notes,
course, instructions, context,       the criteria that are not excluded with
prompt, points, question figures     their allowed scores, solution figures
  │                                  │
  │ solve                            │
  │ cmd_solve → LLM.chat             │
  │ one request per model, run       │
  │ and part, with SOLVE_SYSTEM      │
  │ and solve_user                   │
  ▼                                  │
<exam_id>/answers/<model>[-images]/  │
run<k>/<item>.json (AnswerFile)      │
  └─────────────────┬────────────────┘
                    │ grade      cmd_grade → ask_grader → LLM.chat
                    │            one request per answer, with GRADE_SYSTEM, grade_user and GRADE_SCHEMA;
                    │            check_grade checks each reply, with up to three attempts
                    ▼
<exam_id>/grades/<grader>[-images]/<model>[-images]/run<k>/<item>.json (GradeFile)
                    │
                    │ report     cmd_report → summarize: the points per grader, model and run, and per answer type
                    ▼
_reports/<exams>_<filters>/: items.csv, answers.csv, summary.csv, by_type.csv, selection.json
```

All model requests go through `LLM.chat` in [`llm.py`](../llm.py), which reads the server address and the key from the `.env` file and receives the reply as a stream. The instructions for the two roles are in [`prompts.py`](../prompts.py), and the shape of the items, the check of the grader's replies and the fields of each answer and grade file are in [`exam_items.py`](../exam_items.py). The helper commands in `tools.py` are not part of this sequence: `models`, `vision` and `probe` test the server and the models with generated images and PDFs, and `view` writes the answers of one model as a web page for grading by hand.

## Results folder

```
<results>/
  <exam_id>/answers/<model>[-images]/run<k>/<item>.json               one answer per file (solve)
  <exam_id>/grades/<grader>[-images]/<model>[-images]/run<k>/<item>.json   one grade per file (grade)
  <exam_id>/view/<model>[-images]-run<k>.html                          one model's answers to one exam (view)
  _reports/<exams>_<filters>/items.csv                                 one row per grade (report)
  _reports/<exams>_<filters>/answers.csv                               one row per answer, graded or not (report)
  _reports/<exams>_<filters>/summary.csv, by_type.csv                  the totals (report)
  _reports/<exams>_<filters>/selection.json                            the selection the report covers (report)
```

The exam ID is `<subject>_<exam folder>`, such as `hydrology_2019_hs`, and the item ID is the problem's label followed by the part's, such as `1.a`, or the problem's label alone for a problem with one unlabelled part; the database checks that both are unique. A folder ending in `-images` holds the answers or grades of a run with `--images`, so that runs with and without figures stay apart. `_reports` cannot clash with an exam, since every exam ID contains an underscore after the subject. The fields of each item, answer and grade are defined as TypedDicts in [`exam_items.py`](../exam_items.py) (`ExamItem`, `AnswerFile` and `GradeFile`). The code is type-annotated and passes Pylance's basic type checking, which VS Code can show while editing.

## Choosing the items

`solve`, `grade` and `report` take one or more paths: an exam folder such as `problemdb/data/hydrology/2019_hs`, a subject folder such as `problemdb/data/hydrology`, or the whole `problemdb/data`. `exams.py` finds the exams under them the way the database's own scripts do, and runs the database's `validate.check_exam` on each, which checks the files against the schemas and the conversion rules. If any exam has errors, they are printed (they name files, labels and counts, never exam text) and the command stops before any request; `problemdb/scripts/validate.py` also shows the warnings. Folders with PDFs but no `exam.json` have not been converted yet and are skipped.

Each part with something left to grade becomes one item. Criteria marked as excluded in the database, which cannot be graded, are left out, and the part's points are reduced accordingly; a part whose criteria are all excluded is left out. Problems still marked as drafts are left out unless `--allow-draft` is given, which is meant for testing before the review.

The filters then choose among these items:

| Option | Keeps |
|---|---|
| `--type choice,derivation` | the parts with any of these answer types |
| `--exclude-type drawing` | the parts with none of these answer types |
| `--no-figures` | the parts without figures in the question or in the solution |
| `--no-solution-figures` | the parts whose solution has no figures, which a grader that does not read images can grade |
| `--language de` | the parts of exams in this language |
| `--items FILE` | the parts listed in the file, one `exam_id/item_id` per line, for a pilot or a rerun of chosen parts |

The answer types are derivation, explanation, choice and drawing, and a part may have several. The accepted values come from the database's schemas, so a misspelt type stops the command instead of selecting nothing. Before any request, the command prints one line such as `selected 37 items (112 points) from 4 exam(s); type-choice, no-figures, reviewed only`, and it stops if no item is left. Answers and grades are stored per item whatever the selection, so a run on a wider selection later reuses them.

Each item carries two fingerprints (SHA-256 hashes): `question_hash` of everything the model under test sees, including the bytes of the question's figures, and `grading_hash` of everything the grader sees in addition, including the solution's figures. Answers and grades record them, so that a later correction in the database shows which results it affects.

## Solve

For each model, each run (`--runs`) and each item, `solve` sends one request, with `SOLVE_SYSTEM` (which names the course from `exam.json`) as instructions and, as the message, the exam's instructions, the problem's introduction, the question's ID and points, and the question itself (`solve_user`). Everything in the message comes from `item["question"]`, which `exams.py` fills from the database's solver view, so the official solution, the rubric, the grading notes and the solution's figures never reach a model under test.

With `--images`, the question's figures are sent as images before the text, with a line saying that they are the question's figures, and the answers go to `<model>-images/`. This needs a model that reads images (see `vision` below). Without `--images`, the command first says how many selected items have figures that the models will not see.

The answer is saved in `<exam_id>/answers/<model>/run<k>/<item>.json` together with the raw reply and the settings used: temperature, token limit, prompt version, whether figures were sent and which, the question's fingerprint, the time taken and the tokens. An answer cut off at `--max-tokens` (16,000 by default, the model's reasoning included) is saved and reported as cut off, so it has to be deleted to be requested again with a higher limit. `--time-limit S` cuts off an answer that is still running after S seconds and keeps what it wrote, with finish reason `time`, and a reply that the server ends after S seconds is kept the same way. CSCS ends every request after ten minutes and keeps nothing of it, so a limit just below that, such as 590, keeps the text. Such answers have no token count, since the server sends it only at the end.

`--parallel N` sends up to N requests at the same time, for all models and runs of the command together; the answers are the same as one at a time, since each is a file of its own, and only the order of the console lines changes. The requests go run by run, so that a command stopped early has the first run of every model rather than all runs of a few, and within a run part by part with the models in turn, so that the parallel requests are shared among the models' servers. Before the first request, `solve` checks that every model is on the server, so that a misspelt name stops the command instead of making every request fail.

## Grade

`grade` goes through every answer to the selected items and sends one request per answer to the grader, with `GRADE_SYSTEM` as instructions and, as the message, the exam's instructions, the problem's introduction, the question, the official solution, the exam's grading notes, the criteria with their points and allowed scores, and the answer (`grade_user`). The grader replies with JSON giving the score for each criterion, with a one-sentence reason.

The request also carries the shape of that JSON as a schema (`GRADE_SCHEMA` in `exam_items.py`), and the server then only lets the grader write JSON of that shape; `--no-schema` leaves it out for servers that do not support it. The schema fixes only the fields and their types, because the number of criteria and the scores allowed differ from item to item. `check_grade` checks those: it rejects a reply with the wrong number of steps, with a score that is not among the criterion's allowed scores, or with a total that differs from the sum of the steps. By default a criterion allows every multiple of 0.5 up to its points, and its points themselves (0 or 0.25 for a criterion worth 0.25); the database can list other scores, such as only 0 and 2. A rejected reply is sent back to the grader with the list of problems, for up to three attempts (`--attempts`).

An answer whose question has changed since it was answered (its `question_hash` differs from today's) is not graded; the command names it and counts it, and deleting the answer makes `solve` ask again. Without `--images`, items whose official solution has figures are left out and counted, since the grader would not see what the solution shows. With `--images`, the question's figures and then the solution's are sent before the text, with a line saying which is which, and the grades go to `<grader>-images/`. An empty answer, cut off at the token or time limit before the model wrote anything after its reasoning, gets 0 on every criterion without a request, and its grade records 0 attempts.

The accepted grade is saved in `<exam_id>/grades/<grader>/<model>/run<k>/<item>.json`, together with the IDs of the criteria in the order of the steps, the fingerprints of the grading and of the answer, the number of attempts, the seconds the last request took, the tokens used and the length of the grader's reasoning. Since grades are filed by grader first, a second grader can grade the same answers, `--solvers` limits it to the answers of some models, with or without images, for example to check one model's results, and `--run N` to the answers of one run. The grader's reasoning counts towards `--max-tokens`, whose default of 16,000 leaves room for it on long answers. As in `solve`, `--parallel N` sends up to N requests at the same time, and a grader that is not on the server stops the command before the first request.

## Report

`report` collects the grades of the selected items and compares the fingerprints of each grade with today's items. A grade is stale when its answer has changed or answers a question that has changed (`stale` is `answer` in `items.csv`), or when the solution, the rubric or the notes it was graded with have changed (`grade`). Stale grades are listed but not counted.

It writes into `_reports/<exams>_<filters>/`, where the first part is the exam ID for one exam, the subjects for up to three, or the number of exams, and the second part names the filters:

- `items.csv`: one row per grade, with the exam, item, answer type, number of figures (in all, in the question and in the solution), points, maximum, how the answer ended (`finish_reason`) and its length, flag and staleness, and what the grade cost: its attempts (0 for an empty answer, graded without a request), seconds and tokens;
- `answers.csv`: one row per answer to today's questions, graded or not (model, use of images, run, exam, item), so that an answer a grader failed to grade can be told from one that never arrived;
- `summary.csv`: one row per grader, model and run, and per use of images, with the number of selected items that have an answer and that have a valid grade, the points, the maximum, the percentage, the number of empty answers and the points they were worth, the number of stale and flagged grades, and `whole_exam`, which is `yes` when no filter was given. An empty answer was cut off at the token or time limit before the model wrote anything after its reasoning, and is graded 0; an item without any answer usually reached the server's time limit;
- `by_type.csv`: the same per combination of answer types, such as `drawing+explanation`, so that the groups do not overlap and add up to the summary;
- `selection.json`: the paths and filters, whether drafts were included, the commit of the Hugging Face dataset last pulled, and the IDs of the selected items.

The percentage refers to the selected items and is given only when every one of them has a valid grade. When a grader has graded only some of a model's answers, for example as a second grader on a sample, the row has no percentage, because a share of the whole selection would look like a low score.

## Charts and statistics

`uv run python analysis.py <report folder>` reads a report's `items.csv`, `answers.csv` and `selection.json` and writes six charts, sized for a slide, into `<report folder>/analysis/`. When several graders graded the report's answers, their grades of the same answer would count as runs, so `analysis.py` stops and lists them; `--grader "<name>"`, with a name from that list such as `"Kimi K2.7 with figures"`, reads one of them and writes into `<report folder>/analysis/<the grader's folder>/`.

| File | Shows |
|---|---|
| `coverage.png` | what was measured: how many parts the exams have, how many are graded, and per model the answers written out, cut off at the token or time limit, never received, and not graded by the grader |
| `overall.png` | the score of each model on the parts without any figure, the only parts every model was given |
| `points.png` | where each model's points went: earned, lost on wrong answers, lost on answers cut off or never received, and the share of answers the grader failed to grade, which is left out of the score |
| `figures.png` | the score on the parts without and with figures in the question, or also in the solution for a grader shown the figures |
| `types.png` | the score per kind of answer: calculation, written explanation, multiple choice, and drawing for a grader shown the solution's figures |
| `by_exam.png` | the score per exam, with hatching where at least a quarter of a model's answers never came |

Every chart scores a model on every part it was given, in every run: an answer cut off before anything was written, or never received because the server ended the request at its time limit, scores 0, so that every chart uses the same score. An answer that arrived but that the grader failed to grade is the grader's failure, not the model's: it is left out of the score and shown apart (a report without `answers.csv` cannot tell it from an answer never received, and counts it as 0). A ring next to a dot shows the score over the answers that were written out only; it is optimistic, since the cut-off parts are the harder ones. A model given only the parts without figures, such as one that reads no images, is shown only where all parts are without figures. Each chart has a subtitle saying what the score is and a footer with the caveats of the run: the number of runs, the token limit, the grader, and whether the problems are drafts.

A score is the points earned as a share of the maximum. Its 95% interval comes from a bootstrap over the problems, since the parts of one problem share their introduction: the problems are drawn again with replacement 2,000 times and the score recomputed each time, so the interval shows how much the score depends on which problems happen to be in the benchmark, not grader or run-to-run error. `statistics.csv` also gives the difference between the best model and each other one on the parts without figures, bootstrapped on the same draws for both (paired); the overall chart says which models cannot be told apart from the best one. `coverage.csv` and `statistics.csv` hold the numbers behind the charts. The colors are the reference palette of the charts guide used in this project, checked for color-blind readers; the charts are results and stay in `results/`, which Git ignores.

## Comparing graders

When several graders graded the same answers, `uv run python graders.py <report folder>` compares them and writes into `<report folder>/graders/`:

| File | Shows |
|---|---|
| `agreement.csv` | each pair of graders on the answers both graded: the mean difference in % of the part with its interval, the difference weighted by points, the mean difference in points, which one gives more on average, how often they give the same points, and the correlation, over all parts and per kind of part (no figures, figures in the question, a figure as solution) |
| `alpha.csv` | Krippendorff's alpha for interval data of the text graders together, and of the graders shown the figures, overall, on the contested answers, per kind of part and per kind of answer; and of the models that graded both ways, without and with the figures, on the same answers |
| `consensus.csv` | how far each grader is from the median of the other complete graders of its kind, on the same answers |
| `images.csv` | each grader that also graded with the figures: how far its grades with them are from its grades without them on the same answers, how often they are the same, and the mean of with minus without |
| `leaderboard.csv` | every model's score and rank as each grader sees it, on the parts without figures, on every part the grader graded, and on the answers every complete grader graded |
| `bias.csv` | how much more a grader gives each model than the median of the graders of its kind from other families, and how much more it gives its own family's answer to a part than the other models' answers to the same part |
| `costs.csv` | per grader: grades, empty answers graded without a request, answers it did not grade, median and 90th percentile of seconds and tokens per request, and grades that needed more than one attempt |
| `disagreements.csv` | every written answer that the whole panel of its kind graded, with the points of each grader, the most disputed first |
| `ranking.png` | each model's score under every complete grader, on the parts without figures and on every part all complete graders graded, with how far the grader moves a model and the gap between neighbouring models |
| `consensus.png` | each grader's distance from the others' median, one panel per kind of grader, with the graders that graded only some of the answers below a line |
| `family.png` | each grader's lean on each model's answers, with the grader's own family outlined |
| `images.png` | for each grader that graded both ways, how often the points stayed the same and the mean of with minus without, on parts without figures and with figures in the question |

The charts are drawn from the same tables, in the style of the charts of `analysis.py`, and a chart is left out when its table has nothing to show.

A grader is a model together with whether it was shown the figures, so DeepSeek V4.1 Flash with and without the figures count as two graders. A grader is complete when it graded at least 90% of the parts that any grader of its kind graded; GLM-5.3, which grades a sample, and a grading still under way are not, and the summary marks them, since their numbers rest on other answers than the rest. Grades are compared as shares of the part's maximum, so that a difference of one point weighs more on a two-point part than on an eight-point one. Empty answers are left out of every comparison except the leaderboard, since every grader gives them 0 without a request and they would make the graders look closer than they are. Intervals come from a bootstrap over the problems, as in `analysis.py`.

Alpha is 1 when the graders always give the same points and 0 when they agree no more than grades drawn at random from all the grades given; it handles answers that only some graders graded. About three quarters of the written answers get 0 or full marks from every grader, so the grades vary a lot between answers and alpha stays high even when graders are a few points apart. The contested answers, those on which the graders' median is neither 0 nor full marks, show how far they agree where grading is hard, and the mean differences in `agreement.csv` and `consensus.csv` say how many points a grade is likely to be off. A panel's alpha depends on who is on it, so the panels are made of complete graders only, and the effect of the figures on alpha is measured on the same models and answers, with and without the figures, on the same draws of problems. Which answers are contested also depends on the panel (with three graders a split of 0, 0 and full marks is not contested, with four a split of two and two is), so the contested alphas of the text graders and of the graders shown the figures are not compared with each other.

On a part without any figure, a grader shown the figures received exactly the same request as without them, so `images.csv` there compares the grader with itself, like a second grading. The parts with figures in the question show how much more the figures change. Whether they make the grades better can only be told against grades by hand.

The lean in `bias.csv` is measured against the graders of the same kind (text, or shown the figures) from other families than the grader's and the answer's model's, so that no grader is compared with itself. A lean has less room on answers the others give full marks, which the strong models have more of, so the own-family lines compare a grader's own family's answer to a part with the other models' answers to the same part, overall and within each band of what the others gave: nothing, part of the points, or full marks. That comparison mixes favouritism with a grader's leniency on good answers, since every grader's family here is a strong model and the other models include the weak ones, so the summary and `family.png` compare instead the graders on the same model's answers: a grader favours its own family when its lean on that family's answers is above the other graders' lean on the same answers.

The panel of `disagreements.csv` is the complete text graders for the parts whose solution is not a figure, and the complete graders shown the figures for the others, so that every answer is compared over the same graders; the spread is the standard deviation of the panel's shares. A sample for grading by hand should be drawn from it only once every grading has finished.

`costs.csv` counts as not graded the answers to the parts a grader graded that another grader graded and it did not, whether its grade failed or has not been reached yet; a failed grade leaves no file. The tokens are those the last attempt wrote, without the prompt and its images, and the seconds depend on the server's load and on `--parallel`. In `leaderboard.csv` an answer the grader did not grade is left out, where `analysis.py` counts it as 0.

`--retest <report folder>` adds the grades of a second report of the same answers, such as `results/v2_retest/`, as a second grading by the same grader ("Nemotron 3 Super, second grading"). How far a grader is from its own second grading is the least two graders can be expected to differ. The two reports must come from the same dataset commit. `--run` (default `1`) chooses the run whose answers the graders are compared on, since a later run may be graded by one grader only; `--run all` reads every run.

## Requests

All model calls go through `LLM.chat` in [`llm.py`](../llm.py), which reads the server address and the key from a `.env` file (by default `~/dslab-private/.env`) and receives the reply as a stream, so that the timeout applies to silence rather than to the whole reply. A progress line shows how many characters of reasoning and of answer have arrived; reasoning is counted but not stored, and it counts towards the token limit. A reply is complete only if it ends with the finish reason `stop`, or `length` at the token limit. Any other ending, such as a stream that stopped in transit, raises `IncompleteReply`, whose message gives the seconds since the request was sent: `grade` then asks again, and `solve` leaves the item for its next run.

The Swiss AI server accepts at most 15 requests per minute for each key, over all models together, and refuses the others with the HTTP status 429. `--rate N` (in `solve` and `grade`) spreads the requests of a command evenly, one every 60/N seconds, shared by all its parallel requests. Even spacing matters because the server counts refused requests as well: a burst of 14 at once goes over the limit, and the refused part fills the next minute too. With the Swiss AI server, `--rate 13` and one command at a time stay below the limit. CSCS also ends every request after ten minutes, or after five for some models, and keeps nothing of it; such a request counts as failed (`IncompleteReply`) and a later pass tries again, unless `solve --time-limit` cut the answer off before and kept it. A request that is refused all the same is sent again after the wait the server asks for, or a minute, up to five times; meanwhile no other request of the command starts, and the `openai` library's own retries are switched off, since they would bypass the spacing. The time recorded for each answer starts once the server has accepted the request, so waiting for the rate limit does not count as the model's time. With one request every 4.6 seconds, the requests rather than the models set the pace: one run of nine models over the whole database, with its grading, is about 4,300 requests and takes about five and a half hours.

`grade` sends the official solutions, so it refuses any model whose name starts with neither `CSCS-Inference/` nor `RCP-AIaaS/`, except a model served on localhost, such as by Ollama, and the fake models of the tests. Answers and grades record the version of the prompts (`PROMPT_VERSION` in [`prompts.py`](../prompts.py)), which changes whenever the instructions or messages change; results made with different versions are not comparable. No temperature is sent unless one is given, so each model runs with the sampling settings recommended for it.

| Step | Content of one request | Model |
|---|---|---|
| solve | one part with the exam's instructions and the problem's introduction, and its figures with `--images` | each model under test |
| grade | the same part, its solution, rubric and grading notes, and one answer, and its figures with `--images` | grader |

## Helper commands

`models` lists the models available on the server. Their names start with the provider: those starting with `CSCS-Inference/` are run by CSCS itself and those starting with `RCP-AIaaS/` by EPFL's RCP, and only these may receive solutions and rubrics.

`vision` checks which models read images, with a generated picture of a random four-digit number. `vision --detailed` runs five variants per model: the image after the question, the image first, a system message, three images in one request, and one image the size of a page with small digits. Models that pass are the ones to use with `--images`.

`probe --models <names>` checks whether the server accepts what the toolkit's scorer sends. It makes six requests per model about a random number: one through OpenAI's Responses interface, which the toolkit uses, two with a PDF attached in the toolkit's format, the same two PDFs through the chat interface, and one that requires a JSON schema for the reply. One PDF contains the number as text and the other only as an image, like a scanned page, so the output shows whether a server reads the pages or only extracts their text.

`view <exam> --solver <model>` writes an HTML page into `<exam_id>/view/` with all of one model's answers to one exam, each after the problem's introduction, the question and its figures, with the official solution, its figures and the rubric with the allowed scores folded underneath, so that the answers can be checked by hand. The exam's instructions are shown once at the top. The formulas are rendered in the browser by MathJax, which the page loads from a CDN; only the script is downloaded, and the page itself, with the figures embedded, stays in the results folder. The graders' points and reasons are added only with `--grades`, so that the answers can be checked blind first, and `--images` shows the answers of a run with figures. The page should be opened in a browser, not in an editor that shares open files with an AI assistant.

`uv run python pipeline.py <command> --help` lists the options of each command.

## Local models

To use models in Ollama instead of the Swiss AI server, start Ollama with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve` and add `--env ollama.env` before the command. The first tests used `qwen3:8b` this way.

## Tests

`uv run pytest -q` runs the tests of both parts: `tests/test_pipeline.py` for the pipeline and `problemdb/tests/` for the database. The pipeline's tests use fake models and need no key, network or real exam data. They run on the invented exam in `examples/synthetic-ml/2026_hs/`, which is in the database's format and passes its checks: three parts worth 8 points, with hand-written answers in `examples/planted_answers/` whose planted mistakes have known correct scores, so that a real grader can be tested on it as well. Other tests change a copy of it, for example to add figures, to mark a problem as a draft or to change a solution, and one places marker words in the solution, a criterion and the grading notes and checks that none of them reaches a request of `solve`.
