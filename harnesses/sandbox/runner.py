"""The Python process inside the sandbox: runs the code of one answer, one piece at a time, in one shared namespace.

It reads one JSON object per line on stdin, {"code": "...", "timeout": seconds}, runs the code with exec() in the
same globals as every earlier piece, so that variables, imports and files persist between runs and between the agents
of one answer, and writes one JSON object per line on stdout: {"stdout": what the code printed, "error": the traceback
or "", "files": the PNG files the run created or changed}. Figures still open after a run are saved as plot_<n>.png
and closed, so a model that forgets plt.savefig still gets its plot back.

show_figure(name) draws one of the question's figures, which solve copies into figures/, with a pixel grid, so that
the model can draw on top of it in the same coordinates. It runs only with the standard library and the packages of
the sandbox image (numpy, scipy, sympy, matplotlib), and is started with the working folder as its current folder.
"""

import contextlib
import io
import json
import os
import signal
import sys
import traceback
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")
WORK = Path.cwd()


class RunTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise RunTimeout()


def _pngs() -> dict[str, float]:
    return {str(path.relative_to(WORK)): path.stat().st_mtime_ns for path in WORK.rglob("*.png")
            if path.parts[len(WORK.parts)] != "figures"}


def show_figure(name: str, grid: int = 50):
    """Draw figures/<name> with its pixel coordinates on the axes and a grid every `grid` pixels; returns the axes,
    so that lines and labels can be drawn on top: ax.plot([x0, x1], [y0, y1]) in the figure's pixels (y downwards)."""
    import matplotlib.pyplot as plt

    image = plt.imread(WORK / "figures" / name)
    height, width = image.shape[:2]
    _, ax = plt.subplots(figsize=(width / 100, height / 100), dpi=100)
    ax.imshow(image, extent=(0, width, height, 0))
    ax.set_xticks(range(0, width + 1, grid))
    ax.set_yticks(range(0, height + 1, grid))
    ax.tick_params(labelsize=6)
    ax.grid(True, color="red", alpha=0.3, linewidth=0.5)
    return ax


def _mark_saved_figures() -> None:
    """Make Figure.savefig mark its figure, so that a figure the code saved itself is not saved a second time."""
    try:
        from matplotlib.figure import Figure
    except ImportError:  # a sandbox without matplotlib still runs code
        return

    savefig = Figure.savefig

    def marking(self, *args, **kwargs):
        self._saved_by_code = True
        return savefig(self, *args, **kwargs)

    Figure.savefig = marking


def _save_open_figures(counter: list[int]) -> None:
    if "matplotlib.pyplot" not in sys.modules:
        return
    import matplotlib.pyplot as plt

    for number in plt.get_fignums():
        figure = plt.figure(number)
        if figure.axes and not getattr(figure, "_saved_by_code", False):
            counter[0] += 1
            while (WORK / f"plot_{counter[0]}.png").exists():
                counter[0] += 1
            figure.savefig(WORK / f"plot_{counter[0]}.png", dpi=100, bbox_inches="tight")
    plt.close("all")


def main() -> None:
    namespace: dict = {"__name__": "__main__", "show_figure": show_figure}
    counter = [0]
    reply = sys.stdout  # the protocol's channel; the code's own output goes to a buffer
    signal.signal(signal.SIGALRM, _alarm)
    _mark_saved_figures()
    for line in sys.stdin:
        request = json.loads(line)
        before = _pngs()
        output, error = io.StringIO(), ""
        signal.alarm(max(1, int(request.get("timeout", 60))))
        try:
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                exec(compile(request["code"], "<code>", "exec"), namespace)  # noqa: S102  running it is the point
                _save_open_figures(counter)
        except RunTimeout:
            error = f"the code was stopped after {request.get('timeout', 60)} seconds"
        except BaseException:  # noqa: BLE001  the model's code may raise anything, SystemExit included
            error = traceback.format_exc(limit=3)
        finally:
            signal.alarm(0)
        after = _pngs()
        files = sorted(name for name, stamp in after.items() if before.get(name) != stamp)
        reply.write(json.dumps({"stdout": output.getvalue(), "error": error, "files": files}) + "\n")
        reply.flush()


if __name__ == "__main__":
    main()
