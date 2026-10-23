"""Shared helpers for the problem database: loading exams and problems, and the solver and grader views.

An exam folder is data/<subject>/<exam>/ with exam.json, problems/<label>.json and figures/. The solver view
is built from explicit allowlists, so a field added to the schema later stays hidden from the solver until
someone decides it may be shown.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCRIPTS = ROOT / "scripts"
EXAM_FILE = "exam.json"
PROBLEMS_DIR = "problems"

# The only fields a model under test may see.
SOLVER_EXAM_FIELDS = ("course", "language", "instructions")
SOLVER_PROBLEM_FIELDS = ("label", "context")
SOLVER_PART_FIELDS = ("label", "prompt", "points")
# Provenance only; the grader gets everything else.
GRADER_HIDDEN_EXAM_FIELDS = ("sources",)


def load_json(path: Path) -> Any:
    """Read JSON, rejecting duplicate keys, which json.load would otherwise silently resolve to the last one."""

    def no_duplicates(pairs: list[tuple[str, Any]]) -> dict:
        keys = [key for key, _ in pairs]
        duplicates = sorted({key for key in keys if keys.count(key) > 1})
        if duplicates:
            raise ValueError(f"{path}: duplicate keys {duplicates}")
        return dict(pairs)

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicates)


def write_json(path: Path, data: Any) -> None:
    """Write JSON as the database stores it. json.dumps escapes every backslash, so LaTeX survives intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def schema(name: str) -> dict:
    return load_json(SCRIPTS / f"{name}.schema.json")


def natural_key(label: str) -> list:
    """Sort 2 before 10 and 1.2 before 1.10."""
    return [
        int(piece) if piece.isdigit() else piece for piece in re.split(r"(\d+)", label)
    ]


def exam_dirs(root: Path) -> Iterator[Path]:
    """Every exam folder under root: a folder holding PDFs or an exam.json. root may itself be one."""
    candidates = [root, *sorted(path for path in root.rglob("*") if path.is_dir())]
    for folder in candidates:
        if folder.name in (PROBLEMS_DIR, "figures"):
            continue
        if (folder / EXAM_FILE).exists() or any(folder.glob("*.pdf")):
            yield folder


def expected_exam_id(exam_dir: Path) -> str:
    return f"{exam_dir.parent.name}_{exam_dir.name}"


def load_exam(exam_dir: Path) -> dict:
    return load_json(exam_dir / EXAM_FILE)


def problem_paths(exam_dir: Path) -> list[Path]:
    return sorted(
        (exam_dir / PROBLEMS_DIR).glob("*.json"),
        key=lambda path: natural_key(path.stem),
    )


def iter_problems(exam_dir: Path) -> Iterator[tuple[Path, dict]]:
    for path in problem_paths(exam_dir):
        yield path, load_json(path)


def item_id(problem: dict, part: dict) -> str:
    """The ID of one part, shared by both graders: 1.a, 2.4.b, or 2.1 for an unlabelled single part."""
    return f"{problem['label']}.{part['label']}" if part["label"] else problem["label"]


def scoreable_rubric(part: dict) -> list[dict]:
    return [criterion for criterion in part["rubric"] if "excluded" not in criterion]


def scoreable_points(part: dict) -> float:
    return sum(criterion["points"] for criterion in scoreable_rubric(part))


def score_grid(criterion: dict) -> list[float]:
    """The scores a grader may award for a criterion: its allowed list, or by default every multiple of 0.5 up to
    its points, plus the points themselves (a 0.25 criterion is 0 or 0.25, a 0.75 one 0, 0.5 or 0.75)."""
    if "allowed" in criterion:
        return list(criterion["allowed"])
    points = criterion["points"]
    halves = {
        n // 2 if n % 2 == 0 else n / 2 for n in range(int(points * 2 + 1e-9) + 1)
    }
    return sorted(
        halves | {points}
    )  # whole numbers stay integers: 0, 0.5, 1, not 0.0, 0.5, 1.0


def figures_by_id(problem: dict) -> dict[str, dict]:
    return {figure["id"]: figure for figure in problem["figures"]}


def figure_files(problem: dict, ids: list[str], role: str) -> list[str]:
    """Files of the figures with these IDs and this role, in the order given."""
    figures = figures_by_id(problem)
    return [
        figures[i]["file"] for i in ids if i in figures and figures[i]["role"] == role
    ]


def criterion_key(problem: dict, part: dict, criterion: dict) -> str:
    """The stable name of one criterion across the database: 2.4.a.aT_3h."""
    return f"{item_id(problem, part)}.{criterion['id']}"


def solver_view(exam: dict, problem: dict) -> dict:
    """What a model under test may see: printed text and question figures only. Parts with nothing left to
    grade are left out, since an answer to them could not be scored."""
    view = {field: exam[field] for field in SOLVER_EXAM_FIELDS}
    view.update({field: problem[field] for field in SOLVER_PROBLEM_FIELDS})
    view["parts"] = []
    for part in problem["parts"]:
        if not scoreable_rubric(part):
            continue
        entry = {field: part[field] for field in SOLVER_PART_FIELDS}
        entry["points"] = scoreable_points(part)  # what the answer is graded out of
        entry["figures"] = figure_files(problem, part["figures"], "question")
        view["parts"].append(entry)
    return view


def grader_view(exam: dict, problem: dict) -> dict:
    """What the grader sees: everything except provenance, with each part's solution figures as files."""
    view = {
        key: value
        for key, value in exam.items()
        if key not in GRADER_HIDDEN_EXAM_FIELDS
    }
    view["problem"] = problem
    view["solution_figures"] = {
        part["label"]: figure_files(problem, part["solution_figures"], "solution")
        for part in problem["parts"]
    }
    return view
