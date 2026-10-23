"""Check exam folders against the schema and the rules the schema cannot express, then rebuild data/index.jsonl.

    uv run python scripts/validate.py              # every exam under data/
    uv run python scripts/validate.py data/hydrology/2019_hs

Errors make the exit code non-zero; warnings point at things a person should look at. Folders that hold
PDFs but no exam.json yet are counted as not extracted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import jsonschema

import problemdb as db

TOLERANCE = 1e-9
CORRUPTING = {
    "\x08": "backspace (\\b of \\beta?)",
    "\x0c": "form feed (\\f of \\frac?)",
    "\t": "tab (\\t of \\theta, \\text?)",
    "\r": "carriage return (\\r of \\rho?)",
}
# Lines that would be read as structure by the exam pipeline's items.txt parser.
PIPELINE_MARKER = re.compile(
    r"^(=== item \S+ ===|--- (context|question|solution|rubric) ---)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
LEAK_NGRAM = 6
# Writing systems that do not occur in ETH exams; the exam pipeline's check rejects them too.
FOREIGN_SCRIPTS = (
    "ARABIC",
    "HEBREW",
    "CYRILLIC",
    "CJK",
    "HIRAGANA",
    "KATAKANA",
    "HANGUL",
    "THAI",
    "DEVANAGARI",
)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: str = ""


def close(a: float, b: float) -> bool:
    return abs(a - b) <= TOLERANCE


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def strings(value, where: str):
    """Every string in a JSON value, with a readable location."""
    if isinstance(value, str):
        yield where, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(item, f"{where}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from strings(item, f"{where}[{index}]")


def check_text(value, where: str, report: Report) -> None:
    for location, text in strings(value, where):
        for char, meaning in CORRUPTING.items():
            if char in text:
                report.errors.append(
                    f"{location}: contains a {meaning}; a LaTeX command was probably read as a "
                    "JSON escape"
                )
        for math in re.split(r"(?<!\\)\$", text)[1::2]:
            if re.search(r"\n[A-Za-z]", math):
                report.warnings.append(
                    f"{location}: line break inside $...$ followed by a letter "
                    "(\\n of \\nabla or \\nu?)"
                )
                break
        if PIPELINE_MARKER.search(text):
            report.errors.append(
                f"{location}: a line looks like an items.txt marker and would break the export"
            )
        scripts = sorted(
            {
                unicodedata.name(char, "").split(" ", 1)[0]
                for char in set(text)
                if unicodedata.name(char, "").split(" ", 1)[0] in FOREIGN_SCRIPTS
            }
        )
        if scripts:
            report.errors.append(
                f"{location}: characters from another writing system ({', '.join(scripts)}), "
                "probably a transcription glitch"
            )


def words(text: str) -> list[str]:
    return re.findall(r"[0-9A-Za-zÄÖÜäöüß]+", text.lower())


def ngrams(text: str) -> set[tuple[str, ...]]:
    tokens = words(text)
    return {
        tuple(tokens[i : i + LEAK_NGRAM]) for i in range(len(tokens) - LEAK_NGRAM + 1)
    }


def check_exam_file(exam_dir: Path, report: Report) -> dict | None:
    try:
        exam = db.load_exam(exam_dir)
    except ValueError as error:
        report.errors.append(f"exam.json: {error}")
        return None
    schema_errors = sorted(
        jsonschema.Draft202012Validator(db.schema("exam")).iter_errors(exam), key=str
    )
    for error in schema_errors:
        report.errors.append(
            f"exam.json {'/'.join(map(str, error.path)) or '(root)'}: {error.message}"
        )
    if schema_errors:
        return None
    if exam["exam_id"] != db.expected_exam_id(exam_dir):
        report.errors.append(
            f"exam.json: exam_id {exam['exam_id']!r} should be {db.expected_exam_id(exam_dir)!r}"
        )
    if (
        exam["year"] is not None
        and exam["term"] is not None
        and exam_dir.name != f"{exam['year']}_{exam['term']}"
    ):
        report.errors.append(
            f"exam.json: year and term say {exam['year']}_{exam['term']}, the folder is "
            f"{exam_dir.name}"
        )
    for role, source in exam["sources"].items():
        if source is None:
            continue
        path = exam_dir / source["file"]
        if not path.is_file():
            report.errors.append(
                f"exam.json: {role} file {source['file']} does not exist"
            )
        elif sha256(path) != source["sha256"]:
            report.errors.append(
                f"exam.json: {role} file {source['file']} does not match its sha256"
            )
    check_text(exam, "exam.json", report)
    return exam


def check_part(
    where: str, part: dict, figures: dict[str, dict], report: Report
) -> None:
    rubric_sum = sum(criterion["points"] for criterion in part["rubric"])
    if not close(rubric_sum, part["points"]):
        report.errors.append(
            f"{where}: rubric adds up to {rubric_sum:g}, not the part's {part['points']:g} points"
        )
    if not part["solution"].strip() and db.scoreable_rubric(part):
        if "choice" in part["answer_type"]:
            report.errors.append(
                f"{where}: a choice part needs the key in its solution"
            )
        else:
            report.errors.append(
                f"{where}: empty solution, but some criteria are not excluded"
            )
    for key, role in (("figures", "question"), ("solution_figures", "solution")):
        for figure_id in part[key]:
            figure = figures.get(figure_id)
            if figure is None:
                report.errors.append(f"{where}: unknown figure {figure_id!r} in {key}")
            elif figure["role"] != role:
                report.errors.append(
                    f"{where}: figure {figure_id!r} has role {figure['role']!r}; {key} may "
                    f"only reference {role} figures"
                )
    ids = [criterion["id"].lower() for criterion in part["rubric"]]
    if len(set(ids)) != len(ids):
        report.errors.append(f"{where}: criterion IDs must be unique within the part")
    for n, criterion in enumerate(part["rubric"], 1):
        points, allowed = criterion["points"], criterion.get("allowed")
        if allowed is not None:
            if allowed != sorted(set(allowed)):
                report.errors.append(
                    f"{where} criterion {n}: allowed must be sorted without repeats"
                )
            if 0 not in allowed or not any(close(value, points) for value in allowed):
                report.errors.append(
                    f"{where} criterion {n}: allowed must include 0 and {points:g}"
                )
            if any(value > points + TOLERANCE for value in allowed):
                report.errors.append(
                    f"{where} criterion {n}: allowed goes above {points:g}"
                )
            default = db.score_grid({"points": points})
            finer = [v for v in allowed if not any(close(v, d) for d in default)]
            if finer and "excluded" not in criterion:
                report.warnings.append(
                    f"{where} criterion {n}: allowed scores "
                    f"{', '.join(f'{v:g}' for v in finer)} are finer than the default grid "
                    "(multiples of 0.5 and the maximum); the grader has to support them"
                )
        if not criterion["criterion"].strip():
            report.errors.append(f"{where} criterion {n}: blank criterion text")
    if not part["prompt"].strip():
        report.errors.append(f"{where}: blank prompt")


def handout_ngrams(exam_dir: Path, exam: dict | None) -> set[tuple[str, ...]]:
    """The word sequences printed on the handout, which the leak check ignores. Empty without a handout."""
    source = (exam or {}).get("sources", {}).get("handout")
    if not source or not (exam_dir / source["file"]).is_file():
        return set()
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        reader = PdfReader(exam_dir / source["file"])
        return ngrams("\n".join(page.extract_text() or "" for page in reader.pages))
    except (PyPdfError, ValueError, OSError):
        return set()  # an unreadable handout only makes the leak check stricter


def check_problem(
    path: Path,
    problem: dict,
    exam_dir: Path,
    report: Report,
    handout: set[tuple[str, ...]] = frozenset(),
) -> None:
    where = f"problems/{path.name}"
    if problem["label"] != path.stem:
        report.errors.append(
            f"{where}: label {problem['label']!r} does not match the file name"
        )
    figures = db.figures_by_id(problem)
    if len(figures) != len(problem["figures"]):
        report.errors.append(f"{where}: duplicate figure IDs")
    files = [figure["file"] for figure in problem["figures"]]
    for file in sorted({file for file in files if files.count(file) > 1}):
        report.errors.append(
            f"{where}: {file} is declared under more than one figure ID"
        )
    for figure in problem["figures"]:
        if not (exam_dir / figure["file"]).is_file():
            report.errors.append(
                f"{where}: figure file {figure['file']} does not exist"
            )
    labels = [part["label"].lower() for part in problem["parts"]]
    if len(set(labels)) != len(labels):
        report.errors.append(f"{where}: duplicate part labels")
    if "" in labels and len(labels) > 1:
        report.errors.append(
            f"{where}: only a problem with a single part may leave its label empty"
        )
    part_sum = sum(part["points"] for part in problem["parts"])
    if not close(part_sum, problem["points"]):
        report.errors.append(
            f"{where}: parts add up to {part_sum:g}, not the problem's {problem['points']:g} points"
        )
    used = {
        figure_id
        for part in problem["parts"]
        for figure_id in part["figures"] + part["solution_figures"]
    }
    for figure in problem["figures"]:
        if figure["id"] not in used:
            reader = "solver" if figure["role"] == "question" else "grader"
            report.warnings.append(
                f"{where}: {figure['role']} figure {figure['id']!r} is used by no part, so no "
                f"{reader} would see it"
            )
    for part in problem["parts"]:
        part_where = f"{where} part {part['label']}"
        check_part(part_where, part, figures, report)
        prompt = part["prompt"].strip()
        if prompt and prompt in problem["context"]:
            report.errors.append(
                f"{part_where}: the context repeats the prompt; shared text belongs in the "
                "context only"
            )
        # Text printed on the handout cannot be a leak, whatever the solution repeats of it.
        shared = (
            ngrams(part["solution"])
            & (ngrams(part["prompt"]) | ngrams(problem["context"]))
        ) - handout
        if shared:
            report.warnings.append(
                f"{part_where}: {len(shared)} {LEAK_NGRAM}-word sequence(s) of the solution also "
                "appear in the prompt or context; check that no answer leaked into them"
            )
    check_text(problem, where, report)


def check_exam(exam_dir: Path) -> Report | None:
    """None for a folder that has not been extracted yet."""
    if not (exam_dir / db.EXAM_FILE).exists():
        return None
    report = Report()
    for path in exam_dir.rglob("*"):
        if not path.relative_to(exam_dir).as_posix().isascii():
            report.errors.append(
                f"{path.relative_to(exam_dir)}: path is not plain ASCII"
            )
    exam = check_exam_file(exam_dir, report)
    validator = jsonschema.Draft202012Validator(db.schema("problem"))
    problems, used_figures, item_ids, roles = [], set(), {}, {}
    handout = handout_ngrams(exam_dir, exam)
    for path in db.problem_paths(exam_dir):
        try:
            problem = db.load_json(path)
        except ValueError as error:
            report.errors.append(f"problems/{path.name}: {error}")
            continue
        schema_errors = sorted(validator.iter_errors(problem), key=str)
        for error in schema_errors:
            report.errors.append(
                f"problems/{path.name} {'/'.join(map(str, error.path)) or '(root)'}: {error.message}"
            )
        if schema_errors:
            continue
        check_problem(path, problem, exam_dir, report, handout)
        for figure in problem["figures"]:
            roles.setdefault(figure["file"], set()).add(figure["role"])
        for part in problem["parts"]:
            item = db.item_id(problem, part).lower()
            if item in item_ids:
                report.errors.append(
                    f"problems/{path.name}: item ID {db.item_id(problem, part)} also occurs in "
                    f"problems/{item_ids[item]}"
                )
            item_ids[item] = path.name
        problems.append(problem)
        used_figures.update(figure["file"] for figure in problem["figures"])
    for file, file_roles in sorted(roles.items()):
        if len(file_roles) > 1:
            report.errors.append(
                f"{file} is used both as a question and as a solution figure; a solver must "
                "never receive a solution figure"
            )
    if not db.problem_paths(exam_dir):
        report.errors.append("no problems/*.json yet")
    for path in sorted((exam_dir / "figures").glob("*")):
        if f"figures/{path.name}" not in used_figures:
            report.warnings.append(
                f"figures/{path.name} is not referenced by any problem"
            )
    declared = sum(problem["points"] for problem in problems)
    scoreable = sum(
        db.scoreable_points(part) for problem in problems for part in problem["parts"]
    )
    if (
        exam
        and exam["declared_total"] is not None
        and problems
        and not close(declared, exam["declared_total"])
    ):
        report.errors.append(
            f"problems add up to {declared:g}, not the declared total {exam['declared_total']:g}"
        )
    drafts = sum(problem["status"] == "draft" for problem in problems)
    report.summary = (
        f"{len(problems)} problems, {declared:g} points = {scoreable:g} scoreable + "
        f"{declared - scoreable:g} excluded, {drafts} draft(s)"
    )
    return report


def index_rows(root: Path) -> list[dict]:
    rows = []
    for exam_dir in db.exam_dirs(root):
        if not (exam_dir / db.EXAM_FILE).exists():
            continue
        for path in db.problem_paths(exam_dir):
            try:
                problem = db.load_json(path)
                parts = problem["parts"]
                rows.append(
                    {
                        "exam_id": db.expected_exam_id(exam_dir),
                        "problem": problem["label"],
                        "path": path.relative_to(root).as_posix(),
                        "points": problem["points"],
                        "scoreable_points": sum(
                            db.scoreable_points(part) for part in parts
                        ),
                        "parts": len(parts),
                        "answer_types": sorted(
                            {kind for part in parts for kind in part["answer_type"]}
                        ),
                        "status": problem["status"],
                    }
                )
            except (ValueError, KeyError, TypeError):
                continue  # reported by check_exam
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("paths", nargs="*", type=Path, default=[db.DATA])
    args = parser.parse_args(argv)
    failed, pending = False, []
    for root in args.paths:
        for exam_dir in db.exam_dirs(root.resolve()):
            name = (
                exam_dir.relative_to(db.DATA).as_posix()
                if exam_dir.is_relative_to(db.DATA)
                else str(exam_dir)
            )
            report = check_exam(exam_dir)
            if report is None:
                pending.append(name)
                continue
            failed |= bool(report.errors)
            print(
                f"{name}: {report.summary}; {len(report.errors)} error(s), {len(report.warnings)} warning(s)"
            )
            for message in report.errors:
                print(f"  ERROR  {message}")
            for message in report.warnings:
                print(f"  warn   {message}")
    if pending:
        print(f"not extracted yet ({len(pending)}): {', '.join(pending)}")
    if db.DATA.is_dir():
        rows = index_rows(db.DATA)
        (db.DATA / "index.jsonl").write_text(
            "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
            encoding="utf-8",
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
