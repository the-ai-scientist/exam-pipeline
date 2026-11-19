"""The sandbox: a Python process, one per answer, in which the model can calculate and draw.

Sandbox starts runner.py in a working folder that holds a copy of the question's figures in figures/ (never the
solution's) and nothing else, and sends it the code of each run. The process lives as long as the answer, so variables
and files persist between runs and are shared by every agent of the answer. Three backends start it:

    docker      a container of the image built from harnesses/sandbox/Dockerfile, with no network, a read-only file
                system except the working folder, and limits on memory, processor and processes; for this computer
    apptainer   the same image as an Apptainer file (--sandbox-image <file>.sif), for Euler, where Docker is missing;
                Apptainer has no network switch for ordinary users, so this one relies on the sandbox holding nothing
                worth sending: no key, no database, no solution
    local       a plain subprocess, which can read every file the user can, the API key included: for tests only

A run that takes longer than its timeout is stopped inside the process; a process that dies, or does not answer, is
started again with an empty namespace, and the run says so.
"""

import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import TypedDict

SANDBOX_VERSION = "2"  # of the runner, the image and the loop in agent.py; recorded in every answer that used it
DEFAULT_IMAGE = "exam-sandbox:1"
BACKENDS = ("docker", "apptainer", "local")
RUNNER = Path(__file__).resolve().parent / "runner.py"
RUN_TIMEOUT = 60  # seconds of one run of code
GRACE = 15  # seconds the process gets beyond a run's timeout before it is taken for dead


class Run(TypedDict):
    """One run of code, as the answer file's code_runs keep it."""
    agent: str
    code: str
    stdout: str
    error: str
    files: list[str]  # PNG files the run created or changed, relative to the working folder
    seconds: float


class Sandbox:
    def __init__(self, figures: list[Path], backend: str = "docker", image: str = DEFAULT_IMAGE,
                 timeout: float = RUN_TIMEOUT) -> None:
        if backend not in BACKENDS:
            raise ValueError(f"unknown sandbox backend {backend!r}; one of {', '.join(BACKENDS)}")
        self.backend, self.image, self.timeout = backend, image, timeout
        self.figures = [figure.name for figure in figures]  # the question's figures, in figures/
        self.folder = Path(tempfile.mkdtemp(prefix="exam-sandbox-"))
        self.work = self.folder / "work"
        (self.work / "figures").mkdir(parents=True)
        for figure in figures:
            shutil.copy(figure, self.work / "figures" / figure.name)
        self.process: subprocess.Popen | None = None
        self._start()

    def _command(self) -> list[str]:
        if self.backend == "local":
            return [sys.executable, "-I", "-u", str(RUNNER)]
        if self.backend == "docker":
            return ["docker", "run", "-i", "--rm", "--network", "none", "--read-only", "--tmpfs", "/tmp",
                    "--memory", "2g", "--cpus", "1", "--pids-limit", "128", "--user", f"{os.getuid()}:{os.getgid()}",
                    "-e", "HOME=/tmp", "-v", f"{self.work}:/work",
                    "-v", f"{RUNNER}:/runner.py:ro", "-w", "/work", self.image, "python", "-u", "/runner.py"]
        return ["apptainer", "exec", "--containall", "--cleanenv", "--no-home",
                "--bind", f"{self.work}:/work", "--bind", f"{RUNNER}:/runner.py:ro", "--pwd", "/work", self.image,
                "python", "-u", "/runner.py"]

    def _start(self) -> None:
        # The containers start with their own environment; a local process gets a bare one, with a lasting font cache
        # for matplotlib, which would otherwise be built again for every answer.
        environment = ({"PATH": os.environ.get("PATH", ""), "HOME": str(self.work),
                        "MPLCONFIGDIR": str(Path(tempfile.gettempdir()) / "exam-sandbox-matplotlib")}
                       if self.backend == "local" else None)
        self.process = subprocess.Popen(self._command(), cwd=self.work, env=environment, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)

    def run(self, code: str, agent: str = "answer") -> Run:
        """Run one piece of code in the answer's namespace, and return what it printed, its error and its images."""
        start = time.monotonic()
        result = self._ask({"code": code, "timeout": self.timeout})
        if result is None:  # the process died or hung: start a fresh one, whose namespace is empty
            self.close_process()
            self._start()
            result = {"stdout": "", "files": [],
                      "error": "the sandbox stopped responding and was started again; earlier variables are lost, "
                               "files are kept"}
        return {"agent": agent, "code": code, "stdout": result["stdout"], "error": result["error"],
                "files": result["files"], "seconds": round(time.monotonic() - start, 1)}

    def _ask(self, request: dict) -> dict | None:
        process = self.process
        if process is None or process.poll() is not None or process.stdin is None or process.stdout is None:
            return None
        try:
            process.stdin.write(json.dumps(request) + "\n")
            process.stdin.flush()
            ready, _, _ = select.select([process.stdout], [], [], self.timeout + GRACE)
            line = process.stdout.readline() if ready else ""
            return json.loads(line) if line else None
        except (OSError, ValueError):
            return None

    def path(self, name: str) -> Path | None:
        """The file of that name in the working folder, or None if there is none or the name leads outside it."""
        path = (self.work / name).resolve()
        return path if path.is_file() and path.is_relative_to(self.work.resolve()) else None

    def close_process(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.kill()
            self.process.wait()

    def close(self) -> None:
        self.close_process()
        shutil.rmtree(self.folder, ignore_errors=True)
