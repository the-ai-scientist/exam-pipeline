# Tools: sandbox (calculation and plots)

**Status:** built ([`harnesses/sandbox/`](../../../harnesses/sandbox/), loop in [`harnesses/agent.py`](../../../harnesses/agent.py)) · version 4 · `--sandbox`, with every strategy and modifier

A Python process, one per answer. Every agent's system message gets `TOOLS_NOTE` ([`prompts.py`](../../../prompts.py)), which gives it the sandbox's specification, so that it does not write code the sandbox cannot run, and tells it how to use it.

## What it has

| Package | Version | For |
|---|---|---|
| numpy, scipy | 2.1.3, 1.14.1 | numerics, solving equations, integration, interpolation |
| sympy | 1.13.3 | symbolic derivations |
| matplotlib | 3.9.2 | plots and drawings, to files only |
| pandas | 2.2.3 | tables of data |
| Pillow (`import PIL`) | 11.0.0 | opening and cropping the figures |
| OpenCV (`import cv2`) | 4.10.0.84, headless | finding lines and points in a figure |

They run on Python 3.12, with the standard library and nothing else: there is no internet, and nothing can be installed. Domain solvers, such as frame-analysis packages, are left out on purpose, since they would do the engineering for the model. [`harnesses/sandbox/requirements.txt`](../../../harnesses/sandbox/requirements.txt) is the one list: the Dockerfile installs exactly it, and the prompt is written from it, so the two cannot drift apart; a test checks this.

The specification the model receives names the Python version and every package with its version and import name, says that there is no internet and no display, gives the limits of a run (60 seconds, 2 GB of memory, 6,000 characters of output, 4 images, 8 runs), and lists the question's figures with their size in pixels.

## How the model uses it

- **Running code:** the model ends its message with a ```` ```python ```` block. The block is run, and the next message gives back what it printed, its errors and up to four images it saved, as images. This repeats until the model writes `## Final answer`, at most 8 runs per agent. The code is plain text in the reply rather than a tool call, so it works on every server.
- **Shared state:** variables and files persist between runs and between the agents of one answer. Figures still open after a run are saved as `plot_<n>.png`.
- **The question's figures** are in `figures/`, never the solution's; `show_figure("<name>")` draws one with a pixel grid so that the model can draw on top of it.
- **Handing in figures:** the final answer cites them as `[figure: <file>.png]`. They are saved next to the answer in `<part>.figures/`, and the grader, with `--images`, sees them after the solution's figures. Without `--images`, `grade` leaves such answers out rather than grading them blind. A grade records a fingerprint of the figures too, so a changed figure makes it stale.

A run stops after 60 seconds; a sandbox that dies is started again with an empty namespace, and the model is told. Running code does not count against the agent's time.

**Budget and the closing request.** An agent's code rounds get the budget of a bare answer (`--max-tokens`, `--time-limit`), so the tools buy no extra time. When it is spent, when a round is cut off, after 8 runs, or when the last reply was only code, one closing request follows (`CLOSING_REQUEST` in [`prompts.py`](../../../prompts.py)): reasoning switched off, the list of files the code saved, and an allowance of its own of 2,000 tokens and 60 seconds on top of the budget. Code in its reply is not run. This way work already done, such as a drawing, is always handed in; in the debug run, two models lost their 3.c answers because nothing was left for that last step.

## Backends

| `--sandbox-backend` | Where | Isolation |
|---|---|---|
| `docker` (default) | this computer | no network, read-only file system except the working folder, 2 GB of memory, one processor, 128 processes |
| `apptainer` | Euler | `--containall`, no home folder, a clean environment; no network switch for ordinary users, so it relies on the sandbox holding nothing worth sending |
| `local` | tests only | none: the code can read every file you can, the API key included |

Build the image once with `docker build -t exam-sandbox:2 harnesses/sandbox`, again whenever `requirements.txt` or the Dockerfile changes (with a new tag), and on Euler turn it into a `.sif` file passed with `--sandbox-image`. `solve` checks that the image exists before sending any request.
