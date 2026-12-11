# The sandbox

The sandbox lets every agent of an answer run Python, for calculations and plots (`--sandbox`, with any strategy and modifier). It is implemented in [`harnesses/sandbox/`](../../harnesses/sandbox/) with its loop in [`harnesses/agent.py`](../../harnesses/agent.py), at version 8, and did not improve the answers in first tests in November, so it was not evaluated on the benchmark ([harnesses.md](../harnesses.md#implemented-but-not-pursued-the-judge-and-the-sandbox)). This page describes it in full for anyone who wants to evaluate it.

Each answer gets its own Python process. Every agent's system message gets `TOOLS_NOTE` ([`prompts.py`](../../prompts.py)), which gives it the sandbox's specification, so that it does not write code the sandbox cannot run, and tells it how to use it.

## What it has

| Package | Version | For |
|---|---|---|
| numpy, scipy | 2.1.3, 1.14.1 | numerics, solving equations, integration, interpolation |
| sympy | 1.13.3 | symbolic derivations |
| matplotlib | 3.9.2 | plots and drawings, to files only |
| pandas | 2.2.3 | tables of data |
| Pillow (`import PIL`) | 11.0.0 | opening and cropping the figures |
| OpenCV (`import cv2`) | 4.10.0.84, headless | finding lines and points in a figure |

They run on Python 3.12, with the standard library and nothing else: there is no internet, and nothing can be installed. Domain solvers, such as frame-analysis packages, are left out on purpose, since they would do the engineering for the model. [`harnesses/sandbox/requirements.txt`](../../harnesses/sandbox/requirements.txt) is the one list: the Dockerfile installs exactly it, and the prompt is written from it, so the two cannot drift apart; a test checks this.

The specification the model receives names the Python version and every package with its version and import name, says that there is no internet and no display, gives the limits of a run (60 seconds, 2 GB of memory, 6,000 characters of output, 4 images, 8 runs), and lists the question's figures with their size in pixels.

## How the model uses it

- **Running code:** the model ends its message with a ```` ```python ```` block. The block is run, and the next message gives back what it printed, its errors and up to four images it saved, as images. The reply is ended as soon as that block is closed, unless `## Final answer` comes before it, so the model waits for the real output: DeepSeek otherwise wrote the outputs itself and carried on with them, in one answer for 14 rounds and 100,000 characters within a single reply. This repeats until the model writes `## Final answer`, at most 8 runs per agent. The code is plain text in the reply rather than a tool call, so it works on every server.
- **Shared state:** variables and files persist between runs and between the agents of one answer. Figures still open after a run are saved as `plot_<n>.png`.
- **The question's figures** are in `figures/`, never the solution's, and also in the working folder under their bare names, since models often open them that way (Qwen lost its 3.c drawing to `cv2.imread("3_fig1.png")`, which returns `None` without an error). `show_figure("<name>")` draws one with a pixel grid so that the model can draw on top of it. Any other image name in the code that does not exist after the run, such as `/mnt/data/…`, is pointed out in the feedback, with the right names. An unchanged copy of a question figure is never included as the answer's figure.
- **Code in another form** (DeepSeek writes `<calculation>` tags) is not run. A reply with neither a ```` ```python ```` block nor `## Final answer` ends the loop as the answer, unless the model has run code before or wrote code in such a form: then it is told once that only ```` ```python ```` blocks run (`NO_CODE_NOTE` in [`prompts.py`](../../prompts.py)).
- **What is graded:** the agent's last reply with `## Final answer`, all of it, including the work it wrote above the heading, without its code blocks. Earlier rounds, with their false starts and wrong intermediate results, are left out, since the prompt asks for a complete final answer. An agent that never wrote one hands in everything it wrote.
- **A final answer that cites figures the code has not saved** gets one reminder: create them or drop the citations, then write the final answer again, complete, since only the last version is graded.
- **Figures in the final answer:** the final answer cites them as `[figure: <file>.png]`. They are saved next to the answer in `<item>.figures/`, and the grader, with `--images`, sees them after the solution's figures. Without `--images`, `grade` leaves such answers out rather than grading them blind. A grade records a fingerprint of the figures too, so a changed figure makes it stale.

A run stops after 60 seconds; a sandbox that dies is started again with an empty namespace, and the model is told. Running code does not count against the agent's time.

**Budget and the closing request.** An agent's code rounds get the budget of a bare answer (`--max-tokens`, `--time-limit`), so the tools buy no extra time. When it is spent, when a round is truncated, after 8 runs, when the last reply was only code, was empty, or degenerated into repetition, one closing request follows (`CLOSING_REQUEST` in [`prompts.py`](../../prompts.py)): reasoning switched off, the list of files the code saved, and an allowance of its own of 2,000 tokens and 60 seconds on top of the budget. Code in its reply is not run, and if it fails, the error is kept in the trace. This way work already done, such as a drawing, always reaches the final answer; in the debug run, two models lost their 3.c answers because nothing was left for that last step.

## Backends

| `--sandbox-backend` | Where | Isolation |
|---|---|---|
| `docker` (default) | this computer | no network, read-only file system except the working folder, 2 GB of memory, one processor, 128 processes |
| `apptainer` | Euler | `--containall`, no home folder, a clean environment; no network switch for ordinary users, so it relies on the sandbox holding nothing worth sending |
| `local` | tests only | none: the code can read every file you can, the API key included |

Build the image once with `docker build -t exam-sandbox:2 harnesses/sandbox`, again whenever `requirements.txt` or the Dockerfile changes (with a new tag), and on Euler turn it into a `.sif` file passed with `--sandbox-image`. `solve` checks that the image exists before sending any request.

**Repetition.** A reply that degenerates into repetition, Gemma's token salad ("de L l la L l l…") or a loop of one phrase, is stopped while it streams and cut where the repetition starts: where 200 words in a row have fewer than 24 distinct ones. Normal text, LaTeX included, has about half its words distinct; of the 4,168 answers kept so far, the rule finds the repetition only in Gemma's. The trace marks such a reply `"degenerate": true`.
