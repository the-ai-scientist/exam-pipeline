# problem-db

A private database of ETH D-BAUG exam problems with their official solutions and grading rubrics, used to test
how well language models solve and grade civil-engineering exams. How exams are converted, checked and reviewed is
described in [CONVENTIONS.md](CONVENTIONS.md).

> The exam data is confidential. `data/` is git-ignored and lives only in a private Hugging Face dataset. Never
> send solutions or rubrics to an external model API, and never commit `.env`.

## 1. Installation

### 1.a Python with uv

The project uses [uv](https://docs.astral.sh/uv/) and Python 3.12 (pinned in `.python-version`).

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh   # once, if uv is not installed
uv sync                                           # creates .venv with all dependencies, including dev tools
uv run pytest -q                                  # check that everything works
```

The uv project (`pyproject.toml`, `uv.lock`, `.python-version`) is in the repository root, one folder up, and also
covers the exam pipeline there, so `uv sync` creates `.venv` in the root. uv finds the project from any folder of the
repository, so every script still runs with `uv run python scripts/<name>.py …` from this `problemdb/` folder.
`uv run pytest -q` runs these tests from here, and the tests of both parts from the root.

### 1.b Environment and Hugging Face

The exam data is kept in a private Hugging Face dataset and synced into `data/` with `scripts/hf_sync.py`.

1. Copy the template and fill it in:

   ```sh
   cp .env.example .env
   ```

   | Variable | Meaning |
   |---|---|
   | `HF_DATASET` | ID of the private dataset that holds `data/`, e.g. `my-org/exam-problems` |
   | `HF_TOKEN` | Hugging Face token with write access to it. Leave empty to use a login from `hf auth login` instead |

   Never put a token in a chat, a commit or a shared file; everyone uses their own.

2. Get the data:

   ```sh
   uv run python scripts/hf_sync.py pull
   ```

One test runs the exam pipeline's own checker (`pipeline.py check` in the repository root) on an export, so that
a change on either side that breaks the other shows up in `uv run pytest -q`.

## 2. Scripts

| Script | What it does |
|---|---|
| `validate.py` | Checks exam folders against the schemas and the conversion rules, and rebuilds `data/index.jsonl` |
| `format_json.py` | Rewrites every JSON file in the standard layout, or only lists unformatted files |
| `export_pipeline.py` | Exports one exam into a workspace of the exam pipeline (`items.txt`, `export.json`, figures) |
| `hf_sync.py` | Pulls and pushes `data/` from and to the private Hugging Face dataset |
| `problemdb.py` | Shared library: loading exams and problems, and the solver and grader views (not run directly) |
| `exam.schema.json`, `problem.schema.json` | JSON Schemas for `exam.json` and `problems/<label>.json` |

### validate.py

```sh
uv run python scripts/validate.py                          # every exam under data/
uv run python scripts/validate.py data/hydrology/2019_hs   # one exam
```

It prints, for each exam, its points (total, scoreable and excluded) and the number of draft problems, then
the errors and warnings. Errors include schema violations, point sums that don't add up, missing figures or
broken LaTeX, and they make the exit code non-zero. Warnings point at things a person should look at, such as
text shared between a solution and its prompt (a possible answer leak). Folders with PDFs but no `exam.json`
are reported as not extracted.

### format_json.py

```sh
uv run python scripts/format_json.py                 # rewrite unformatted files in the whole repository
uv run python scripts/format_json.py data/grundbau   # only these files or folders
uv run python scripts/format_json.py --check         # only list them; exit code 1 if any
```

Content, key order and LaTeX backslashes are kept as they are. A file that does not parse or repeats a key is
reported and left untouched. Run it before every push.

### export_pipeline.py

```sh
uv run python scripts/export_pipeline.py data/hydrology/2019_hs --out ~/dslab-private/hydrology_2019_hs
```

Each part becomes one item `<problem>.<part>`. Excluded criteria are left out and the part's points reduced
accordingly. The exam must pass `validate.py`, and problems with `status: "draft"` are refused unless
`--allow-draft` is given, which is meant only for testing before a review. The script refuses to overwrite an
existing `items.txt`. Check the result with the pipeline's own checker:

```sh
cd .. && python3 pipeline.py check ~/dslab-private/hydrology_2019_hs
```

### hf_sync.py

```sh
uv run python scripts/hf_sync.py pull                             # take the dataset's latest changes
uv run python scripts/hf_sync.py push -m "Hydrology reviewed"     # upload data/ as a new commit
uv run python scripts/hf_sync.py fetch <commit> --out <folder>    # one exact version, e.g. for a benchmark run
```

It works like a careful git without branches. `.hf_state.json` (git-ignored) remembers your last pull or push.
`pull` keeps your own edits and stops at a file both sides changed (`--force` takes the dataset's version).
`push` refuses unless the dataset is private, `validate.py` passes and your last pull is the dataset's latest
commit, so a teammate's upload is never overwritten. `--repo <id>` overrides `HF_DATASET`. Problems need not be
reviewed to be pushed: their `status` travels with them, and the export refuses drafts. Always `pull` before you
edit, then `push`.

### problemdb.py

A library used by the other scripts and the tests:

```python
import problemdb as db

exam = db.load_exam(exam_dir)
for path, problem in db.iter_problems(exam_dir):
    shown_to_model = db.solver_view(exam, problem)   # only allowlisted fields: no solutions, rubrics or notes
    for_grader = db.grader_view(exam, problem)       # everything except provenance
```

The solver view is built from explicit allowlists, so a field added to the schema later stays hidden from the
model until someone decides it may be shown.
