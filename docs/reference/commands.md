# Commands

This page is the reference for the commands. [how-it-works.md](../how-it-works.md) follows one question through every step with the files it produces, and `uv run python pipeline.py <command> --help` lists every option.

| Command | What it does | What it writes |
|---|---|---|
| `solve` | lets the models under test answer the selected questions, through a harness | one answer file per model, run and question, in `<exam_id>/answers/` |
| `grade` | sends each saved answer to a grader with the question, the official solution and the rubric | one grade file per answer and grader, in `<exam_id>/grades/` |
| `report` | collects the grades of one harness and checks that they are still current | tables in `_reports/<exam-or-group>[_<filters>][~<harness>]/` |

`solve` and `grade` skip every answer or grade whose file already exists, so running a command again continues where it stopped, and deleting a file requests it again. Everything goes into `results/` by default, which Git ignores. Four options come before the command and hold for all of them: `--results` changes the results folder, `--env` the file with the server's address and key, `--timeout` the seconds of silence after which a request is given up, and `--fake` replaces the models by canned replies, for the tests. The [helper commands](#helper-commands) and the scripts that chart a report are described further down.

## Choosing the items

`solve`, `grade` and `report` take one or more paths: an exam folder such as `problemdb/data/hydrology/2019_hs`, a subject folder, or the whole `problemdb/data`. Every exam is first checked with the database's own validator; if one has errors, they are printed (file names, labels and counts, never exam text) and the command stops before any request.

Each part with something left to grade becomes one item. Criteria that the database marks as excluded are left out and the part's points reduced accordingly. Problems still marked as drafts are left out unless `--allow-draft` is given. The filters then choose among the items:

| Option | Keeps |
|---|---|
| `--type choice,derivation` | the questions with any of these answer types (derivation, explanation, choice, drawing) |
| `--exclude-type drawing` | the questions with none of these answer types |
| `--no-figures` | the questions without figures in the question or in the solution |
| `--no-solution-figures` | the questions whose solution has no figure, which a grader not given the figures can grade |
| `--language de` | the questions of exams in this language |
| `--items FILE` | the questions listed in the file, one `exam_id/item_id` per line |

The results pages instead group the questions into four question types (calculation, explanation, multiple choice and drawing), defined under the table of exams in [benchmark.md](../benchmark.md#the-exams).

Before any request, the command prints what it selected, such as `selected 37 items (112 points) from 4 exam(s)`. Each item carries two fingerprints: `question_hash` of everything the model under test sees, figures included, and `grading_hash` of what the grader sees in addition. Answers and grades record them, so a later correction in the database shows which results it affects.

## solve

For each model, each run (`--runs`, or only run N with `--run N`) and each item, `solve` lets the model answer through a harness. The default, the bare strategy alone, sends one request with the exam's instructions, the problem's introduction, the question's ID and points, and the question. All of it comes from the database's solver view, so the solution, rubric, grading notes and solution figures never reach a model under test, whatever the harness. With `--images` the question's figures are sent as images before the text, and the answers go into `<model>-images/`.

The harness is chosen with these options, which [harnesses.md](../harnesses.md) describes; [harness-code.md](harness-code.md) explains how to change or add a component:

| Option | Effect |
|---|---|
| `--harness NAME` | the strategy: `bare` (the default), `correct` or `judge` |
| `--sandbox` | lets every agent run Python (`--sandbox-backend docker\|apptainer\|local`, `--sandbox-image`) |
| `--continuations N` | continues a request that timed out in up to N further requests given the model's reasoning (`--continue-mode conclude\|think`, conclude by default); only a request that reached `--time-limit` is continued, so it needs a time limit |
| `--rag PASSAGES` | adds to every request the passages that `retrieval.py` retrieved for the question beforehand ([harness-code.md](harness-code.md#building-the-rag-passages)) |
| `--concise` | adds the concise note; every modifier has a switch of its own |

The answers of any harness other than the bare strategy alone go into folders of their own, `<model>~<harness>[-images]`, such as `DeepSeek…~bare+concise-images/`, so they never mix with the bare answers.

Three limits apply to an answer, and they are separate:

| Limit | Option and default | What it covers |
|---|---|---|
| Budget of an agent | `--max-tokens` (16,000; every [run script](../../runs/README.md) since v2 passes 48,000) and `--time-limit S` (none) | all the requests of one agent together, reasoning included; an answer that reaches either is kept as written, with finish reason `length` or `time` |
| Continuation allowance | `--continuations N` | each continuation gets a fresh budget of a bare answer, on top of the agent's |
| Silence timeout | `--timeout` before the command (`API_TIMEOUT_SECONDS` of the `.env` file, or 600) | one request that receives nothing for this long is given up and counts as failed, so it is sent again at the next start |

We added the time limit because CSCS ends every request after ten minutes (five for Gemma and Apertus 70B) and keeps nothing of it. It counts from the moment the server accepts each request, so waiting for the rate limit does not count. The sandbox's closing request also has a small allowance of its own ([sandbox.md](sandbox.md)).

Without the sandbox, `solve` keeps the requests of an answer in progress in `<item>.partial.json`, so a rerun after a failed request, such as a continuation that the server ends, sends again only what had not gone through. With the sandbox an answer always starts afresh, since the sandbox's state cannot be replayed. The same replay lets the correct strategy take its proposals from an earlier run with `--proposals <results folder>` ([harnesses.md](../harnesses.md#the-corrector)).

`--parallel N` sends up to N requests at the same time. The requests go run by run, and within a run question by question with the models in turn, so a command stopped early has the first run of every model.

<details>
<summary>What an answer file records</summary>

The answer file keeps the reply together with the settings: token limit, prompt version, the figures sent, the question's fingerprint, the time and the tokens. Every answer since the harnesses were added also keeps:

- `harness` and `harness_version`: the harness's name and the versions of its parts;
- `submitted_by`: the agent that wrote the graded answer, and `figures`: the figures included in the answer, saved in `<item>.figures/`;
- `agents`: each agent's requests, tokens and seconds, and `code_runs`: every run of code;
- `trace`: every request, with the agent, the messages as sent (images replaced by a placeholder), the reply, the model's reasoning (kept even when the request timed out), how it ended, its tokens and time, and when it started and ended (`started`, `ended`, UTC). A continuation is marked with its number (`continuation`), and a request taken over from `<item>.partial.json` or from `--proposals` is marked `replayed`.

`finish_reason` says how the last request of the agent that wrote the answer ended and `first_finish_reason` how its first one did, so an answer that a continuation finished has `first_finish_reason` `time` and `finish_reason` `stop`.

</details>

## grade

`grade` reads the saved answers to the selected questions in every answer folder, whatever the harness, and sends each one that has no grade yet to the grader, together with the question, the official solution, the grading notes and the rubric criteria with their allowed scores. The grader replies with a score and a one-sentence reason for each criterion. Grades are filed by grader first, in `<exam_id>/grades/<grader>[-images]/<answer folder>/run<k>/`, so several graders can grade the same answers. `--solvers` limits grading to some models' answers and `--run N` to one run.

Some answers are not sent:

- Without `--images`, questions whose solution has figures are left out, since the grader would not see what the solution shows, and so are answers that include figures of their own. With `--images`, the question's figures, the solution's and the answer's own are sent as images, and the grades go into `<grader>-images/`.
- An empty answer, whose request stopped before the model wrote any answer text after its reasoning, gets 0 without a request.
- An answer whose question has changed since it was answered is not graded.

The grader may write up to 16,000 tokens per grade, reasoning included (`--max-tokens`).

`grade` refuses any model whose name starts with neither `CSCS-Inference/` nor `RCP-AIaaS/` (except a model on localhost and the fake models of the tests), since only these may receive solutions and rubrics.

<details>
<summary>How the grader's reply is checked</summary>

The reply follows a JSON schema that the server enforces (`--no-schema` leaves it out). The schema fixes only the shape, so `check_grade` checks the rest: one score per criterion, each one the criterion allows, and a total that is their sum. A rejected reply is sent back with the list of problems, for up to three attempts in all (`--attempts`). By default a criterion allows every multiple of 0.5 up to its points; the database can list other scores.

</details>

## report

`report` collects the grades of the selected items for one harness, the bare strategy alone by default; `--harness`, `--sandbox`, `--continuations` (with `--continue-mode`), `--rag` and the modifier switches choose another, so every chart and table made from one report compares the models under the same harness. It compares each grade's fingerprints with today's items: a grade is stale when the answer, its figures or the question have changed, or when the solution, rubric or notes it was graded with have changed, and stale grades are listed but not counted. It warns when the answers were given with several prompt versions. It writes into `_reports/<exam-or-group>[_<filters>][~<harness>]/`: the exam ID for one exam, the subjects joined by `+` for up to three, or `<N>-exams` for more, then the filters if any, and the harness for any harness other than the bare strategy alone, such as `_reports/synthetic-ml_2026_hs/` or `_reports/10-exams~bare+concise/`:

- `items.csv`: one row per grade, with the item, its answer types and figures, the points and maximum, how the answer ended and its length, and the grade's attempts, seconds and tokens;
- `answers.csv`: one row per answer, graded or not, so that an answer the grader failed to grade can be told from one that never arrived;
- `summary.csv`: one row per grader, model and run, with the answers and valid grades, points, maximum and percentage, and the empty, stale and flagged answers;
- `by_type.csv`: the same per combination of answer types;
- `selection.json`: the paths and filters, the harness, the dataset commit and the IDs of the selected items.

The percentage is given only when every selected item has a valid grade, so that a grader who graded only a sample does not look like a low score.

## Charts of the models: analysis.py

`uv run python analysis.py <report folder> --grader "<grader>"` writes six charts, `coverage.csv` and `statistics.csv` into `<report folder>/analysis/<grader folder>/`. When the report has the grades of one grader only, `--grader` can be left out and the files go directly into `<report folder>/analysis/`. When it has several, the option is required, since their grades would otherwise count as runs, and the script lists them.

| File | Shows |
|---|---|
| `coverage.png` | how many questions the exams have, how many are graded, and per model the answers written, empty ("cut off before anything was written"), never received, and not graded |
| `overall.png` | each model's score on the questions without any figure, which in v2 were the only questions every model was given |
| `points.png` | where each model's points went: earned, lost on wrong answers, lost on empty answers or answers never received |
| `figures.png` | the score on the questions without figures and on those with figures in the question or the solution |
| `types.png` | the score per question type: calculation, explanation, multiple choice, and drawing for a grader given the figures; a question of several types counts in each of them |
| `by_exam.png` | the score per exam, hatched where at least a quarter of a model's answers were empty or never received |

Scores and their 95% intervals are computed as in [benchmark.md](../benchmark.md#scores-and-statistics): an empty answer scores 0, an answer the grader failed to grade is left out and shown apart, and the intervals come from 2,000 bootstrap draws of the problems. A ring next to a dot gives the score over the answers written out only, which is optimistic, since the questions with empty answers are the harder ones. `statistics.csv` gives the difference between the best model and each other one on the same draws, and `overall.png` marks the models whose difference from the best is not statistically significant.

## Comparing graders: graders.py

`uv run python graders.py <report folder>` compares the graders that graded the same answers and writes tables and charts into `<report folder>/graders/`. A grader is a model together with whether it was given the figures, and a grading pass is complete when it graded at least 90% as many different questions as the pass that graded the most in the same panel (text-only or with figures). Grades are compared as shares of the question's maximum points, and empty answers are left out, since every grader gives them 0.

| File | Shows |
|---|---|
| `agreement.csv` | each pair of graders: mean difference, how often they give the same points, correlation |
| `alpha.csv` | Krippendorff's alpha of the text-only graders and of the graders given the figures, overall and on the answers whose median panel grade is partial credit |
| `consensus.csv`, `consensus.png` | how far each grader is from the median of the other complete graders of its kind |
| `leaderboard.csv`, `ranking.png` | each model's score and rank under every grader |
| `bias.csv`, `family.png` | how much more a grader gives each model than graders of other families, with its own family outlined |
| `images.csv`, `images.png` | for a model that graded both ways, how much the figures change its grades |
| `costs.csv` | per grader: grades, failures, seconds and tokens per request, retries |
| `disagreements.csv` | every written answer the whole panel graded, the most disputed first |

`--run` (default `1`) chooses the run to compare on, since run 2 was graded by one grader only; `--run all` reads every run. `--retest <report folder>` reads a second grading of the same answers by the same graders from another report, which measures how much a grader's points vary when it grades the same answer again. [graders.md](../results/graders.md) explains how we read these numbers.

## Where the models fail: failures.py

`uv run python failures.py <report folder> --grader "<grader>"` reads the same report and the grader's grade files, and writes into `<report folder>/failures/<grader folder>/` how the strong models and the others earn and lose their points by question type, figures and exam (`ways.csv`, `ways_types.png`, `ways_exams.png`), where on the rubric the written answers lose points, the questions every strong model fails, the failures in both runs or in one, and a regression on the features of a question. Its docstring describes each table, and [failure-modes.md](../results/failure-modes.md) the results for v2.

## Requests and limits

All requests go through `LLM.chat` in [`llm.py`](../../llm.py), which reads the server address and key from `~/dslab-private/.env` (`--env` changes it) and receives the reply as a stream. A request that receives nothing for `API_TIMEOUT_SECONDS` of the `.env` file (600 if it is not set) is given up and counts as failed; `--timeout` sets another value for one command, which helps when a server stops replying without closing the connection.

The Swiss AI server accepts at most 15 requests per minute per key, over all models together, and counts refused requests too. `--rate N` spreads a command's requests evenly, one every 60/N seconds; we use `--rate 13` with one command at a time.

No temperature is sent unless one is given (`--temperature`), so each model runs with its recommended settings. Answers and grades record the prompt version (`PROMPT_VERSION` in `prompts.py`), and results made with different versions are not comparable.

<details>
<summary>How failed requests are retried</summary>

A reply that stops before the model has finished, other than at the token limit, raises `IncompleteReply`: `grade` asks again, and `solve` leaves the item for its next start. A request that the server refuses for the rate limit is sent again after the wait the server asks for, or a minute, for up to five attempts in all.

</details>

## Helper commands

- `models` lists the models on the server. Those starting with `CSCS-Inference/` run at CSCS and those starting with `RCP-AIaaS/` at EPFL's RCP.
- `vision` checks which models read images, with a generated picture of a random number. `--models` chooses the models, every CSCS model by default. `--detailed` tries five variants, such as three images in one request. Models that pass can be used with `--images`.
- `view <exam> --solver <model>` writes one model's answers to one exam as a web page, with the solution and rubric folded underneath, for checking by hand, into `<results>/<exam_id>/view/<model>-run<k>.html`. It reads the answers of the bare harness only, so it does not find those of a run with the continuation or another harness. The graders' points are added only with `--grades`, so the answers can be checked blind first. `--run N` chooses the run, `--images` the answers given with figures, and `--allow-draft` includes draft problems. Open the page in a browser, not in an editor that shares open files with an AI assistant.

To use a model in Ollama instead of the Swiss AI server, start it with `OLLAMA_CONTEXT_LENGTH=32768 ollama serve` and put `--env ollama.env` before the command.

## Code map

The question branch carries only what a model under test may see; the grading branch carries the solutions and rubrics, which only the grader sees.

```mermaid
flowchart TD
    DB["<b>problemdb/data/{subject}/{exam}/</b><br/>exam.json, problems/{label}.json, figures/"]
    DB -->|"exams.selected_items: validate each exam, one item per part<br/>with something left to grade, then the filters"| Q
    DB --> GR
    Q["<b>item[question]</b> (problemdb.solver_view)<br/>course, instructions, context,<br/>prompt, points, question figures"]
    GR["<b>item[grading]</b><br/>official solution, grading notes,<br/>criteria with their allowed scores, solution figures"]
    Q -->|"solve: per model, run and item, the harness's requests<br/>(bare: one, with SOLVE_SYSTEM)"| A["<b>{exam_id}/answers/{model}[~{harness}][-images]/run{k}/{item}.json</b>"]
    A --> GD
    Q --> GD
    GR --> GD
    GD["grade: one request per answer (GRADE_SYSTEM, GRADE_SCHEMA),<br/>each reply checked, up to three attempts"]
    GD --> GF["<b>{exam_id}/grades/{grader}[-images]/{model}[~{harness}][-images]/run{k}/{item}.json</b>"]
    GF -->|"report"| R["<b>_reports/{exam-or-group}[_{filters}][~{harness}]/</b><br/>items.csv, answers.csv, summary.csv, by_type.csv, selection.json"]
    R -->|"analysis.py, graders.py, failures.py"| C["<b>_reports/.../analysis/, graders/ and failures/</b><br/>charts and tables"]
```

The exam ID is `<subject>_<exam folder>`, such as `hydrology_2019_hs`, and the item ID is the problem's label followed by the part's, such as `1.a`. A folder ending in `-images` holds the answers or grades of a run with `--images`, so runs with and without figures stay apart.

## Files

The modules that the [README](../../README.md#repository-structure) does not describe:

```text
exams.py             reads the exams of the database: checks, items, filters
prompts.py           the instructions for the models under test and the grader
exam_items.py        shapes of items, answers and grades; grader-reply check
llm.py               server connection, rate limit, fake models for the tests
analysis.py          charts and bootstrap statistics of a report
graders.py           agreement, bias and cost of several graders
failures.py          where models fail: question types, empty or wrong answers
tools.py             the helper commands models, vision and view
common.py, images.py shared helpers: files, names, images
```

## Tests

`uv run pytest -q` runs the tests of the pipeline (`tests/`) and of the database (`problemdb/tests/`). The pipeline's tests use fake models and need no key, network or real exam. They run on the synthetic example exam in [`examples/`](../../examples/README.md), and one places marker words in the solution, a criterion and the grading notes and checks that none of them reaches a request of `solve`.

## Known problems

The final review of the code found these problems, which we left as they are because a fix would change numbers already reported or because the runs they affect are over.

- `analysis.py` scores every model over the number of runs of the model with the most, so in a report that mixes models with one and two runs, the missing run of the others counts as never received. It prints a warning when this happens. No result in the docs comes from such a report: the continuation comparison makes one report per model for this reason.
- An answer that arrived but that the grader failed to grade is left out of the maximum by `analysis.py` and counted as lost by `failures.py` (outcome `not graded`). In v2 this concerns 3 of the 4,108 answers.
- A connection error that arrives just as the time limit passes, before the limit is noticed, loses the text received until then, although a stream that simply stops at that point is kept as truncated. `solve` writes no answer and asks again at its next start.
- When the server refuses a request for the rate limit, the pause holds back only the requests that have not reserved a start time yet. Those already waiting for theirs still go out and may be refused in turn, and are then sent again like the first.
- Before 24 November the time limit was checked only when a piece of the reply arrived, so a server that went silent could hold a request past it. 7 of the 4,108 answers of v2 ran 33 to 291 seconds over, and they were graded as they were. Since then a thread of its own reads the stream, and the limit holds.
- An answer that timed out has no token count, since the server sends the counts in the last piece of the stream, which never comes.
