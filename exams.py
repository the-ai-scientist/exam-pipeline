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
# The values the filters accept, taken from problemdb's schemas so that they cannot drift apart.
ANSWER_TYPES = db.schema("problem")["$defs"]["part"]["properties"]["answer_type"]["items"]["enum"]
LANGUAGES = db.schema("exam")["properties"]["language"]["enum"]


def answer_types(text: str) -> list[str]:
    """Parse a comma-separated list of answer types, refusing a type that does not exist, so that a typo is an error
    instead of an empty selection."""
    types = [name.strip() for name in text.split(",") if name.strip()]
    unknown = [name for name in types if name not in ANSWER_TYPES]
    if unknown or not types:
        raise argparse.ArgumentTypeError(f"expected answer types out of {', '.join(ANSWER_TYPES)}, not {text!r}")
    return types


def add_selection_arguments(parser: argparse.ArgumentParser) -> None:
    """The arguments that choose the items, shared by solve, grade and report."""
    parser.add_argument("paths", nargs="+", type=Path, help=PATHS_HELP)
    parser.add_argument("--type", type=answer_types, metavar="TYPES",
                        help=f"keep the parts with any of these answer types ({', '.join(ANSWER_TYPES)}), "
                             "comma-separated")
    parser.add_argument("--exclude-type", type=answer_types, metavar="TYPES",
                        help="leave out the parts with any of these answer types, comma-separated")
    parser.add_argument("--no-figures", action="store_true",
                        help="leave out the parts with figures in the question or in the solution")
    parser.add_argument("--no-solution-figures", action="store_true",
                        help="leave out the parts whose solution has figures, which only a grader that reads images "
                             "can grade")
    parser.add_argument("--language", choices=LANGUAGES, help="keep the exams in this language")
    parser.add_argument("--items", type=Path, metavar="FILE",
                        help="keep only the parts listed in this file, one exam_id/item_id per line, such as "
                             "hydrology_2019_hs/2.4.a, for a pilot or a rerun of chosen parts")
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
                "exam_id": exam["exam_id"], "item_id": db.item_id(problem, part), "problem": problem["label"],
                "exam_dir": str(folder),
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


def has_figures(item: ExamItem) -> bool:
    return bool(item["question"]["figures"] or item["grading"]["solution_figures"])


def filters(args: argparse.Namespace) -> list[str]:
    """The filters given on the command line, as short words that also name the report's folder."""
    words = []
    if args.type:
        words.append("type-" + "+".join(args.type))
    if args.exclude_type:
        words.append("not-" + "+".join(args.exclude_type))
    if args.no_figures:
        words.append("no-figures")
    if args.no_solution_figures:
        words.append("no-solution-figures")
    if args.language:
        words.append(f"language-{args.language}")
    if args.items:
        words.append(f"items-{args.items.stem}")
    return words


def listed_items(path: Path | None) -> set[str] | None:
    """The exam_id/item_id lines of a --items file, or None without one; blank lines and # comments are skipped."""
    if path is None:
        return None
    lines = path.expanduser().read_text(encoding="utf-8").splitlines()
    return {line.strip() for line in lines if line.strip() and not line.startswith("#")}


def select(items: list[ExamItem], args: argparse.Namespace) -> list[ExamItem]:
    """The items that pass the filters of add_selection_arguments."""
    listed = listed_items(args.items)
    return [
        item for item in items
        if (not args.type or set(item["answer_type"]) & set(args.type))
        and not (args.exclude_type and set(item["answer_type"]) & set(args.exclude_type))
        and not (args.no_figures and has_figures(item))
        and not (args.no_solution_figures and item["grading"]["solution_figures"])
        and (not args.language or item["language"] == args.language)
        and (listed is None or f"{item['exam_id']}/{item['item_id']}" in listed)
    ]


def selected_items(args: argparse.Namespace) -> list[ExamItem]:
    """Load the items under args.paths and apply the filters. Prints one line with counts only, and exits before
    anything is sent if no item is left."""
    items = select(load_items(args.paths, args.allow_draft), args)
    if not items:
        sys.exit("No item passes the filters.")
    exams = len({item["exam_id"] for item in items})
    points = sum(item["question"]["points"] for item in items)
    status = "drafts included" if args.allow_draft else "reviewed only"
    print(f"selected {len(items)} items ({points:g} points) from {exams} exam(s); "
          + ", ".join(filters(args) + [status]))
    return items


def report_name(items: list[ExamItem], words: list[str]) -> str:
    """The folder name of a report on these items: the exam ID for one exam, otherwise the subjects, followed by
    the filters."""
    exams = sorted({item["exam_id"] for item in items})
    subjects = sorted({exam_id.split("_", 1)[0] for exam_id in exams})  # exam IDs are <subject>_<exam folder>
    if len(exams) == 1:
        base = exams[0]
    else:
        base = "+".join(subjects) if len(subjects) <= 3 else f"{len(exams)}-exams"
    return "_".join([base, *words])


def dataset_commit() -> str | None:
    """The commit of the Hugging Face dataset that hf_sync.py last pulled into problemdb/data, if any."""
    state = db.ROOT / ".hf_state.json"
    return json.loads(state.read_text(encoding="utf-8")).get("commit") if state.exists() else None
