# Question database

The question database holds the ETH civil engineering (D-BAUG) exams of the benchmark with their official
solutions and grading rubrics. This folder contains the scripts that check and sync the data, the JSON schemas and
the tests; the data itself is kept in a private Hugging Face dataset and downloaded into `data/`. How an exam is
converted, checked and reviewed is described in [CONVENTIONS.md](CONVENTIONS.md).

The dataset holds eleven exams. The benchmark uses ten of them and leaves out the physics exam, which is not
specific to civil engineering ([benchmark](../docs/benchmark.md)).

> The exam data is confidential. `data/` is git-ignored and stored only in the private dataset, and `.env` is
> never committed. Solutions and rubrics are sent only to models hosted by CSCS or RCP, or run locally, and exams,
> solutions and answers stay out of public repositories, chats and cloud tools, as the
> [data protection rules](../docs/benchmark.md#data-protection) describe.

## Format

Each exam is a folder `data/<subject>/<year>_<term>/` with an `exam.json` (instructions, grading notes and
totals), one JSON file per problem in `problems/`, and the figures as images in `figures/`. A problem file holds
the introduction shared by its parts (`context`), the list of its figures, and the parts. Each part has its
prompt, points, official solution and a rubric that splits its points into criteria, and refers to the figures it
shows by their ID.

[`examples/synthetic-ml/2026_hs/`](../examples/synthetic-ml/2026_hs/) is an invented exam in this format.
[How the pipeline works](../docs/how-it-works.md#1-how-an-exam-is-stored) walks through one of its problems and
shows which fields the solver and the grader see.

## Setup

All commands in this README run from this folder (`problemdb/`). The uv project is in the repository root and also
covers the exam pipeline, so install uv and the dependencies as described in the
[main README](../README.md#installation-and-offline-tests). `uv run pytest -q` then runs this folder's tests from
here, and all tests of the repository from the root.

### Access to the data

`scripts/hf_sync.py` syncs `data/` with the private Hugging Face dataset. Copy the template and fill it in:

```sh
cp .env.example .env
```

| Variable | Meaning |
|---|---|
| `HF_DATASET` | ID of the private dataset, e.g. `my-org/exam-problems` |
| `HF_TOKEN` | Your own [Hugging Face access token](https://huggingface.co/docs/hub/security-tokens#what-are-user-access-tokens). Leave it empty to use a login made with `hf auth login` |

Read access to the dataset is enough to download it with `pull` and `fetch`; uploading with `push` requires write
access. Never put a token in a chat, a commit or a shared file. Then download the data:

```sh
uv run python scripts/hf_sync.py pull
```

## Scripts

| Script | What it does |
|---|---|
| [`validate.py`](scripts/validate.py) | Checks exams against the schemas and the conversion rules, and rebuilds `data/index.jsonl` |
| [`format_json.py`](scripts/format_json.py) | Rewrites JSON files in the standard layout, or only lists the unformatted ones |
| [`hf_sync.py`](scripts/hf_sync.py) | Pulls and pushes `data/` from and to the private dataset |
| [`problemdb.py`](scripts/problemdb.py) | Shared library: loads exams and problems and builds the solver and grader views (not run directly) |
| [`exam.schema.json`](scripts/exam.schema.json), [`problem.schema.json`](scripts/problem.schema.json) | JSON Schemas for `exam.json` and `problems/<label>.json` |

### validate.py

```sh
# every exam under data/
uv run python scripts/validate.py
# one exam, here the synthetic one
uv run python scripts/validate.py ../examples/synthetic-ml/2026_hs
```

For each exam it prints the points (total, scoreable and excluded) and the number of draft problems, then the
errors and warnings. Errors include schema violations, point sums that don't add up, missing figures or broken
LaTeX, and they make the exit code non-zero. Warnings point at things a person should look at, such as text
shared between a solution and its prompt (a possible answer leak). Folders with PDFs but no `exam.json` are
reported as not extracted. When `data/` exists, the script then rebuilds `data/index.jsonl` from all exams in it,
even when it checked a single exam such as the synthetic one (`synthetic-ml_2026_hs`).

### format_json.py

```sh
# rewrite unformatted files
uv run python scripts/format_json.py
# only these files or folders
uv run python scripts/format_json.py data/grundbau
# only list unformatted files; exit code 1 if there are any
uv run python scripts/format_json.py --check
```

Without arguments it covers the JSON files in `data/`, `scripts/` and `tests/`. Content, key order and LaTeX
backslashes are kept as they are. A file that does not parse or repeats a key is reported and left untouched. Run
it before every push.

### hf_sync.py

```sh
# take the dataset's latest changes
uv run python scripts/hf_sync.py pull
# upload data/ as a new commit
uv run python scripts/hf_sync.py push -m "Hydrology reviewed"
# download one exact version into an empty folder
uv run python scripts/hf_sync.py fetch <commit> --out <folder>
```

It works like a careful git without branches. `.hf_state.json` (git-ignored) remembers your last pull or push.
`pull` keeps your own edits and stops at a file both sides changed (`--force` takes the dataset's version).
`push` refuses unless the dataset is private, `validate.py` passes and your last pull is the dataset's latest
commit, so a teammate's upload is never overwritten. `fetch` serves, for example, to get the exact version
a benchmark run used. `--repo <id>`, given before the subcommand, overrides `HF_DATASET`. Problems need not be reviewed
to be pushed: their `status` travels with them, and the exam pipeline leaves drafts out. Always `pull` before you
edit, then `push`.

### problemdb.py

A library used by the other scripts, the tests and the exam pipeline (`exams.py`):

```python
import problemdb as db

exam = db.load_exam(exam_dir)
for path, problem in db.iter_problems(exam_dir):
    shown_to_model = db.solver_view(exam, problem)  # allowlisted fields only
    for_grader = db.grader_view(exam, problem)      # all but provenance
```

The solver view is built from explicit allowlists, so it contains no solutions, rubrics or notes, and a field
added to the schema later stays hidden from the model until someone decides it may be shown. The pipeline builds what the model sees with `solver_view` and assembles the grader's half itself in `exams.py`, so `grader_view` is used only by the tests.
