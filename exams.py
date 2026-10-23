"""The exams of the question database in problemdb/, as the pipeline uses them: one ExamItem per part that can be
graded. This is the only module that imports problemdb's code.

What a model under test sees comes only from problemdb.solver_view, which builds it from explicit allowlists, so a
field added to the database later stays hidden from the models until someone allows it there. Before an exam is
used, problemdb's validate.check_exam checks it against the schemas and the conversion rules; an exam with errors
stops the command before any request. Its messages name files, labels and counts, never exam text.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

from exam_items import Criterion, ExamItem, Grading, Question

# problemdb's scripts import each other by their bare names (import problemdb as db), so the pipeline imports them
# the same way. Without this line, `import problemdb` would import the folder problemdb/ next to this file as an
# empty package.
sys.path.insert(0, str(Path(__file__).resolve().parent / "problemdb" / "scripts"))
import problemdb as db  # noqa: E402
import validate  # noqa: E402

PATHS_HELP = ("exam folders, subject folders or the whole data folder of the question database, such as "
              "problemdb/data/hydrology/2019_hs, problemdb/data/hydrology or problemdb/data")


def add_selection_arguments(parser: argparse.ArgumentParser) -> None:
    """The arguments that choose the items, shared by solve, grade and report."""
    parser.add_argument("paths", nargs="+", type=Path, help=PATHS_HELP)
    parser.add_argument("--allow-draft", action="store_true",
                        help="include problems that are still drafts, which have not been reviewed yet")


def content_hash(data: object, folder: Path, files: list[str]) -> str:
    """A fingerprint of the data and of the files' bytes: any change to either changes it."""
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode("utf-8"))
    for file in files:
        digest.update((folder / file).read_bytes())
    return digest.hexdigest()


def items_of_exam(folder: Path, allow_draft: bool) -> tuple[list[ExamItem], int]:
    """The items of one exam that passed validate.check_exam, and the number of draft problems left out."""
    exam = db.load_exam(folder)
    items: list[ExamItem] = []
    drafts = 0
    for _, problem in db.iter_problems(folder):
        if problem["status"] != "reviewed" and not allow_draft:
            drafts += 1
            continue
        view = db.solver_view(exam, problem)
        parts = {part["label"]: part for part in problem["parts"]}
        for shown in view["parts"]:  # the parts with something left to grade
            part = parts[shown["label"]]
            question: Question = {
                "course": view["course"], "instructions": view["instructions"], "context": view["context"],
                "prompt": shown["prompt"], "points": shown["points"], "figures": shown["figures"],
            }
            rubric: list[Criterion] = [
                {"id": c["id"], "points": c["points"], "criterion": c["criterion"], "allowed": db.score_grid(c)}
                for c in db.scoreable_rubric(part)
            ]
            grading: Grading = {
                "solution": part["solution"], "notes": exam["notes"], "rubric": rubric,
                "solution_figures": db.figure_files(problem, part["solution_figures"], "solution"),
            }
            items.append({
                "exam_id": exam["exam_id"], "item_id": db.item_id(problem, part), "exam_dir": str(folder),
                "language": exam["language"], "answer_type": sorted(part["answer_type"]),
                "status": problem["status"], "question": question, "grading": grading,
                "question_hash": content_hash(question, folder, question["figures"]),
                "grading_hash": content_hash(grading, folder, grading["solution_figures"]),
            })
    return items, drafts


def load_items(paths: list[Path], allow_draft: bool) -> list[ExamItem]:
    """Every part that can be graded in the exams under these paths, in the database's order. Draft problems are
    left out unless allow_draft. Exits before anything is sent if an exam does not pass validate.check_exam, or if
    the paths hold no items."""
    for path in paths:
        if not path.expanduser().is_dir():
            sys.exit(f"{path} is not a folder.")
    folders = sorted({folder.resolve() for path in paths for folder in db.exam_dirs(path.expanduser())})
    items: list[ExamItem] = []
    failed = unconverted = drafts = 0
    for folder in folders:
        report = validate.check_exam(folder)
        if report is None:  # PDFs, but not converted yet
            unconverted += 1
            continue
        if report.errors:
            failed += 1
            print(f"{db.expected_exam_id(folder)}: {len(report.errors)} error(s)")
            for message in report.errors:
                print(f"  {message}")
            continue
        found, left_out = items_of_exam(folder, allow_draft)
        items += found
        drafts += left_out
    if failed:
        sys.exit(f"{failed} exam(s) do not pass problemdb's checks, so nothing was sent. Fix them first; "
                 "problemdb/scripts/validate.py shows the warnings too.")
    if unconverted:
        print(f"{unconverted} folder(s) with PDFs but no exam.json skipped")
    if drafts:
        print(f"{drafts} draft problem(s) left out; --allow-draft includes them")
    if not items:
        sys.exit(f"No items to use in {', '.join(map(str, paths))}.")
    return items


def report_name(items: list[ExamItem]) -> str:
    """The folder name of a report on these items: the exam ID for one exam, otherwise the subjects."""
    exams = sorted({item["exam_id"] for item in items})
    subjects = sorted({exam_id.split("_", 1)[0] for exam_id in exams})  # exam IDs are <subject>_<exam folder>
    if len(exams) == 1:
        return exams[0]
    return "+".join(subjects) if len(subjects) <= 3 else f"{len(exams)}-exams"
