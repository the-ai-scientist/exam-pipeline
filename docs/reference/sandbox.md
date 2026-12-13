# The sandbox

The sandbox lets every agent of an answer run Python for calculations and plots (`--sandbox`, with any strategy and modifier). It is implemented, at version 8, but did not improve the answers in first tests in November, so it was not evaluated on the benchmark ([harnesses.md](../harnesses.md#implemented-but-not-pursued-the-judge-and-the-sandbox)). This page describes it for anyone who wants to evaluate it. The code is in [`harnesses/sandbox/`](../../harnesses/sandbox/), and its loop in [`harnesses/agent.py`](../../harnesses/agent.py).

## Backends

Each answer gets its own Python process, started by one of three backends:

| `--sandbox-backend` | Where | Isolation |
|---|---|---|
| `docker` (default) | this computer | no network, read-only file system except the working folder and `/tmp`, 2 GB of memory, one processor, 128 processes |
| `apptainer` | Euler | `--containall`, `--cleanenv` and `--no-home`: no home folder and a clean environment, but the network stays open and no memory limit is set |
| `local` | tests only | none: the code can read every file you can, the API key included |

Build the image once with `docker build -t exam-sandbox:2 harnesses/sandbox`, again whenever `requirements.txt` or the Dockerfile changes (with a new tag in `DEFAULT_IMAGE` and a new `SANDBOX_VERSION`, both in `harnesses/sandbox/__init__.py`), and on Euler turn it into a `.sif` file passed with `--sandbox-image`. `solve` checks that the image exists before sending any request.

## What it has

The sandbox runs Python 3.12 with numpy, scipy, sympy, matplotlib, pandas, Pillow and OpenCV (headless), at the versions pinned in [`harnesses/sandbox/requirements.txt`](../../harnesses/sandbox/requirements.txt), and nothing can be installed. Domain solvers, such as frame-analysis packages, are left out on purpose, since they would do the engineering for the model. The requirements file is the one list: the Dockerfile installs exactly it, the prompt is written from it, and a test checks that they agree.

Every agent's system message gets `TOOLS_NOTE` ([`prompts.py`](../../prompts.py)), with the sandbox's specification so that the model does not write code the sandbox cannot run: the Python version, every package with its version and import name, no internet and no display, the limits of a run (60 seconds, 2 GB of memory, 6,000 characters of output, 4 images per run, 8 runs per agent), and the question's figures with their size in pixels.

## How the model uses it

1. The model ends its message with a ```` ```python ```` block. The reply is stopped as soon as the block is closed, so the model waits for the real output instead of inventing it.
2. The next message gives back what the code printed, its errors and up to four images it saved. Variables and files persist between runs and between the agents of one answer, and the question's figures, never the solution's, are in `figures/`.
3. The model writes `## Final answer`, citing the figures it wants graded as `[figure: <file>.png]`. An agent runs code at most 8 times.

What is graded is the agent's last reply with `## Final answer`, all of it, including the work above the heading, without its code blocks. The figures it cites are saved next to the answer in `<item>.figures/`, and the grader, with `--images`, sees them after the solution's figures; without `--images`, `grade` leaves such answers out.

**Budget and the closing request.** An agent's code rounds share the budget of a bare answer (`--max-tokens`, `--time-limit`), so the tools buy no extra time; each run of code has its own timeout of 60 seconds, outside that budget. When the budget is spent, a round is cut off, the model has run code 8 times, or its last reply was only code, empty or repetitive, one closing request follows (`CLOSING_REQUEST` in [`prompts.py`](../../prompts.py)). It switches reasoning off, lists the files the code saved, and has an allowance of its own of 2,000 tokens and 60 seconds, which gives the model a chance to submit its work and cite the figures it saved. Code in its reply is not run. With the continuation, after a request that timed out, the closing request instead gets that request's reasoning and the full budget of a bare answer.

<details>
<summary>Edge cases of the loop</summary>

- **Code in another form** (DeepSeek writes `<calculation>` tags) is not run. A reply with neither a ```` ```python ```` block nor `## Final answer` ends the loop as the answer, unless the model has run code before or wrote code in such a form: then it is told once that only ```` ```python ```` blocks run (`NO_CODE_NOTE` in [`prompts.py`](../../prompts.py)).
- **Figure names.** The question's figures are also in the working folder under their bare names, since models often open them that way, and `show_figure("<name>")` draws one with a pixel grid so that the model can draw on top of it. Any other image name in the code that does not exist after the run, such as `/mnt/data/…`, is pointed out in the feedback, with the right names. Figures still open after a run are saved as `plot_<n>.png`, and an unchanged copy of a question figure is never included as the answer's figure.
- **Missing figures.** A final answer that cites figures the code has not saved gets one reminder: create them or drop the citations, then write the final answer again, complete, since only the last version is graded.
- **No final answer.** An agent that never wrote `## Final answer` hands in everything it wrote.
- **A sandbox that dies** is started again with an empty namespace, and the model is told.
- **Repetition.** A reply that degenerates into repetition is stopped while it streams and cut where the repetition starts: where 200 words in a row have fewer than 24 distinct ones. The trace marks such a reply `"degenerate": true`.
- **Figures in a grade.** A grade records a fingerprint of the answer's figures too, so a changed figure makes it stale.

</details>
