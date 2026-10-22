"""Helpers shared by the main steps in pipeline.py and the helper commands in tools.py: the exam workspace,
JSON and CSV files, and cleaning up model replies."""

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import exam_items

SYNCED_FOLDERS = [Path.home() / "Documents", Path.home() / "Desktop"]
ITEM_START_RE = re.compile(r"^=== item ", re.MULTILINE | re.IGNORECASE)
PAGE_RE = re.compile(r"^===== page (\d+) =====$", re.MULTILINE)  # page markers written by extract
IMAGES_SUFFIX = "-images"  # ends the draft folder of a model that decomposed from page images
ALMOST_EMPTY = 50  # a page with fewer characters of text is blank, holds only a picture, or is scanned


def join_pages(pages: Iterable[tuple[int, str]]) -> str:
    """The text of the (number, text) pages, each after a marker line, as extract writes it and split_pages reads it."""
    return "".join(f"\n===== page {number} =====\n{text}" for number, text in pages)


def is_almost_empty(page_text: str) -> bool:
    return len(page_text.strip()) < ALMOST_EMPTY


def page_image(workspace: Path, number: int) -> Path:
    """The image of a page, as extract --images renders it."""
    return workspace / "pages" / f"page_{number:02d}.png"


def draft_folder(workspace: Path, model: str, images: bool) -> Path:
    """Where decompose keeps one model's exercise drafts: draft_parts/<model>, or <model>-images from page images."""
    return workspace / "draft_parts" / (slug(model) + (IMAGES_SUFFIX if images else ""))


def split_pages(text: str) -> dict[int, str]:
    """Return {page number: page text} for the text written by extract."""
    pieces = PAGE_RE.split(text)
    return {int(number): body for number, body in zip(pieces[1::2], pieces[2::2])}


def page_count(workspace: Path) -> int | None:
    """The number of pages of the exam, from source.json or extracted.txt (both written by extract), or None."""
    if (workspace / "source.json").exists():
        return read_json(workspace / "source.json")["pages"]
    if (workspace / "extracted.txt").exists():
        return len(split_pages((workspace / "extracted.txt").read_text(encoding="utf-8")))
    return None


def open_workspace(path: str | Path, fake: bool) -> Path:
    """Resolve the workspace and refuse folders that sync to iCloud, unless running on synthetic data."""
    workspace = Path(path).expanduser().resolve()
    if not fake and any(workspace.is_relative_to(folder.resolve()) for folder in SYNCED_FOLDERS):
        sys.exit(f"Refusing {workspace}: Documents and Desktop sync to iCloud. Use a folder in ~/dslab-private.")
    workspace.mkdir(parents=True, exist_ok=True)
    return workspace


def require_file(path: Path, hint: str) -> None:
    """Exit with a hint, instead of a traceback, when a file that an earlier step writes is missing."""
    if not path.exists():
        sys.exit(f"{path.name} not found. {hint}")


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


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def model_list(text: str) -> list[str]:
    return [name.strip() for name in text.split(",") if name.strip()]


def strip_thinking(text: str) -> str:
    """Remove the <think>...</think> block that some reasoning models put before their answer."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def strip_fence(text: str) -> str:
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines)


def parse_json(text: str) -> dict:
    """Return the JSON object in a model reply, ignoring a code fence or text around it."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def items_of_exercise(draft: str, label: str) -> tuple[str, list[str]]:
    """Keep the items whose ID belongs to the exercise: the label itself, or the label followed by
    anything but a digit (exercise 1 keeps 1, 1a and 1.b, not 2a or 10). Returns the kept items as
    text and the IDs that were left out."""
    starts = [match.start() for match in ITEM_START_RE.finditer(draft)]
    kept, ignored = [], []
    for begin, end in zip(starts, starts[1:] + [len(draft)]):
        block = draft[begin:end]
        header = exam_items.ITEM_RE.match(block.splitlines()[0])
        item_id = header.group(1) if header else "?"
        if re.match(rf"{re.escape(label)}(?![0-9])", item_id):
            kept.append(block.strip() + "\n")
        else:
            ignored.append(item_id)
    return "\n".join(kept), ignored
