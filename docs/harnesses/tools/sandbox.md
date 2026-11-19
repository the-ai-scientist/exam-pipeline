# Tools: sandbox (calculation and plots)

**Status:** built ([`harnesses/sandbox/`](../../../harnesses/sandbox/), loop in [`harnesses/agent.py`](../../../harnesses/agent.py)) · version 1 · `--sandbox`, with every strategy and modifier

A Python process, one per answer, with numpy, scipy, sympy and matplotlib. Every agent's system message gets `TOOLS_NOTE` ([`prompts.py`](../../../prompts.py)), which tells it how to use the sandbox:

- **Running code:** the model ends its message with a ```` ```python ```` block. The block is run, and the next message gives back what it printed, its errors and up to four images it saved, as images. This repeats until the model writes `## Final answer`, at most 8 runs per agent, after which it is asked for its final answer. The code is plain text in the reply rather than a tool call, so it works on every server.
- **Shared state:** variables and files persist between runs and between the agents of one answer. Figures still open after a run are saved as `plot_<n>.png`.
- **The question's figures** are in `figures/`, never the solution's; `show_figure("<name>")` draws one with a pixel grid so that the model can draw on top of it.
- **Handing in figures:** the final answer cites them as `[figure: <file>.png]`. They are saved next to the answer in `<part>.figures/`, and the grader, with `--images`, sees them after the solution's figures. Without `--images`, `grade` leaves such answers out rather than grading them blind. A grade records a fingerprint of the figures too, so a changed figure makes it stale.

A run stops after 60 seconds; a sandbox that dies is started again with an empty namespace, and the model is told. Running code does not count against the agent's time.

## Backends

| `--sandbox-backend` | Where | Isolation |
|---|---|---|
| `docker` (default) | this computer | no network, read-only file system except the working folder, 2 GB of memory, one processor, 128 processes |
| `apptainer` | Euler | `--containall`, no home folder, a clean environment; no network switch for ordinary users, so it relies on the sandbox holding nothing worth sending |
| `local` | tests only | none: the code can read every file you can, the API key included |

Build the image once with `docker build -t exam-sandbox:1 harnesses/sandbox`, and on Euler turn it into a `.sif` file passed with `--sandbox-image`. `solve` checks that the image exists before sending any request.
