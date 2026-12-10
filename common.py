"""Helpers shared by the main steps in pipeline.py and the helper commands in tools.py: the results folder, JSON
and CSV files, and cleaning up model replies."""

import csv
import hashlib
import json
import re
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, UTC
from pathlib import Path
from typing import Any

DEFAULT_RESULTS = Path(__file__).resolve().parent / "results"  # answers, grades and reports; ignored by git
IMAGES_SUFFIX = "-images"  # ends the folder of a model that was sent the figures (--images)
BARE_HARNESS = "bare"  # the harness of baseline v2: one request with the v2 prompts (harnesses.py)
HARNESS_SEPARATOR = "~"  # between a model's name and its harness in a folder name; slug() never writes it
ANSWER_FIGURES = ".figures"  # <item>.figures/ next to <item>.json holds the figures an answer hands in


def open_results(path: str | Path) -> Path:
    """The results folder, created if it does not exist yet."""
    results = Path(path).expanduser().resolve()
    results.mkdir(parents=True, exist_ok=True)
    return results


def read_json(path: Path) -> Any:
    """The content of a JSON file, typed Any until the caller labels it: answer: AnswerFile = read_json(path)."""
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: object) -> None:
    """Write through a temporary file, so an interrupted run never leaves half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


_PRINT_LOCK = threading.Lock()


def say(text: str) -> None:
    """Print one line, also from several threads at once, without two lines running into each other."""
    with _PRINT_LOCK:
        print(text, flush=True)


def run_parallel[T, R](function: Callable[[T], R], tasks: list[T], workers: int) -> list[R]:
    """Call the function on every task, at most `workers` at the same time, and return the results in the order of
    the tasks. Ctrl-C cancels the tasks that have not started; the requests already sent are finished first."""
    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    try:
        return list(pool.map(function, tasks))
    except KeyboardInterrupt:
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        pool.shutdown()


def text_hash(text: str) -> str:
    """A fingerprint of a text, such as an answer: a grade records the one of the answer it graded."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def answer_hash(text: str, figures: list[Path]) -> str:
    """The fingerprint of an answer that a grade records: of its text, and of the bytes of its figures when it hands
    any in, so that a changed figure makes the grade stale too. Without figures it is text_hash, as before."""
    if not figures:
        return text_hash(text)
    digest = hashlib.sha256(text.encode("utf-8"))
    for figure in figures:
        digest.update(hashlib.sha256(figure.read_bytes()).digest())
    return digest.hexdigest()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def model_folder(model: str, images: bool, harness: str = BARE_HARNESS) -> str:
    """The folder of a model's answers or grades: its name, followed by ~<harness> when it answered through a harness
    other than the bare one, and ending in -images when it was sent the figures, so that runs with and without them,
    and with each harness, stay apart. The bare harness adds nothing, so v2's folders keep their names."""
    through = "" if harness == BARE_HARNESS else HARNESS_SEPARATOR + harness
    return slug(model) + through + (IMAGES_SUFFIX if images else "")


def model_list(text: str) -> list[str]:
    return [name.strip() for name in text.split(",") if name.strip()]


def strip_thinking(text: str) -> str:
    """Remove the reasoning that some models put in their reply before the answer: a <think>...</think> block, a
    <think> block that was never closed, as in a reply cut off while the model was still reasoning, and everything
    before a </think> whose opening tag the server left out."""
    text = re.sub(r"<think>.*?(?:</think>|\Z)", "", text, flags=re.DOTALL)
    return text.rsplit("</think>", 1)[-1].strip()


def parse_json(text: str) -> dict:
    """Return the JSON object in a model reply, ignoring a code fence or text around it."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])
