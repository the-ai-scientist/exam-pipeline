"""Export one exam into a workspace of the exam pipeline (~/ethz/exam-pipeline): items.txt and figures/.

    uv run python scripts/export_pipeline.py data/hydrology/2019_hs --out ~/dslab-private/hydrology_2019_hs

Each part becomes one item with the ID <problem>.<part>; its context is the exam's instructions followed by the
problem's context, repeated in every item as that pipeline expects. export.json lists, for each item, its rubric
lines in order (the pipeline stores grades by step number) with ID, points and the scores allowed, and its
question figures (figures/question/, for the solver) and solution figures (figures/solution/, for the grader
only). Excluded criteria are left out and the part's points reduced accordingly; a part
with nothing left is left out. total_points is the sum of what remains, which the pipeline's check compares
with the items. The exam must pass validate.py, and drafts are refused unless --allow-draft is given, which
is only meant for testing the export before a review.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

import problemdb as db
import validate


def num(value: float) -> str:
    """Short when that is exact (2, 0.25), otherwise every digit: f"{1/3:g}" would turn three thirds into 0.999999."""
    short = f"{value:g}"
    return short if float(short) == value else repr(value)


def pipeline_type(part: dict) -> str:
    return "explanation" if part["answer_type"] == ["explanation"] else "derivation"


def rubric_line(criterion: dict) -> str:
    line = f"{num(criterion['points'])} | {criterion['criterion']}"
    if "allowed" in criterion:
        line += f" (only {', '.join(map(num, criterion['allowed']))} points)"
    return line


def exported_figure(file: str, role: str) -> str:
    """Question and solution figures go to separate folders, so that sending
    figures/question/ can never send a solution figure."""
    return f"figures/{role}/{Path(file).name}"


def item_text(
    problem: dict, part: dict, question: dict, context: str, notes: str
) -> str:
    """One item. Everything the solver will see (context, question, points) comes from the solver view, so the
    allowlist in problemdb also covers this path; the solution and rubric come from the part itself."""
    solution = part["solution"].strip()
    if notes.strip():
        solution += f"\n\nGrading conventions for this exam: {notes.strip()}"
    lines = [
        f"=== item {db.item_id(problem, part)} ===",
        f"max_points: {num(question['points'])}",
        f"type: {pipeline_type(part)}",
        "needs_review: no",
    ]
    if context.strip():
        lines += ["--- context ---", context.strip()]
    lines += [
        "--- question ---",
        question["prompt"].strip(),
        "--- solution ---",
        solution,
        "--- rubric ---",
        *map(rubric_line, db.scoreable_rubric(part)),
    ]
    return "\n".join(lines)


def export(
    exam_dir: Path, out: Path, allow_draft: bool = False
) -> tuple[int, float, list[str]]:
    """Write items.txt and figures/ into out. Returns (items, total points, notes for the console)."""
    report = validate.check_exam(exam_dir)
    if report is None:
        raise SystemExit(f"{exam_dir}: no exam.json, nothing to export")
    if report.errors:
        raise SystemExit(
            f"{exam_dir}: {len(report.errors)} validation error(s); run validate.py first"
        )
    exam = db.load_exam(exam_dir)
    problems = [problem for _, problem in db.iter_problems(exam_dir)]
    drafts = [
        problem["label"] for problem in problems if problem["status"] != "reviewed"
    ]
    if drafts and not allow_draft:
        raise SystemExit(
            f"problems {', '.join(drafts)} are still drafts; review them first"
        )
    notes, items, figures, sidecar = [], [], set(), {}
    for problem in problems:
        view = db.solver_view(exam, problem)
        questions = {question["label"]: question for question in view["parts"]}
        for part in problem["parts"]:
            if part["label"] not in questions:
                notes.append(
                    f"{db.item_id(problem, part)} left out: every criterion is excluded"
                )
                continue
            question = questions[part["label"]]
            instructions = view["instructions"].strip()
            context = "\n\n".join(
                text
                for text in (
                    f"Exam instructions:\n{instructions}" if instructions else "",
                    view["context"],
                )
                if text
            )
            items.append(item_text(problem, part, question, context, exam["notes"]))
            solution_figures = db.figure_files(
                problem, part["solution_figures"], "solution"
            )
            figures.update((file, "question") for file in question["figures"])
            figures.update((file, "solution") for file in solution_figures)
            sidecar[db.item_id(problem, part)] = {
                "criteria": [
                    {
                        "id": criterion["id"],
                        "points": criterion["points"],
                        "allowed": db.score_grid(criterion),
                    }
                    for criterion in db.scoreable_rubric(part)
                ],
                "question_figures": [
                    exported_figure(file, "question") for file in question["figures"]
                ],
                "solution_figures": [
                    exported_figure(file, "solution") for file in solution_figures
                ],
            }
    total = sum(
        db.scoreable_points(part) for problem in problems for part in problem["parts"]
    )
    header = [f"exam: {exam['exam_id']}", f"total_points: {num(total)}"]
    if drafts:
        header.insert(0, "# DRAFT EXPORT: not reviewed, for testing only")
    out.mkdir(parents=True, exist_ok=True)
    (out / "items.txt").write_text(
        "\n".join(header) + "\n\n" + "\n\n".join(items) + "\n", encoding="utf-8"
    )
    for file, role in sorted(figures):
        target = out / exported_figure(file, role)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(exam_dir / file, target)
    (out / "export.json").write_text(
        json.dumps(
            {"exam_id": exam["exam_id"], "items": sidecar}, ensure_ascii=False, indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    if figures:
        notes.append(
            f"{len(figures)} figure(s) copied to figures/question/ and figures/solution/, listed per item "
            "in export.json; the "
            "pipeline does not send images yet"
        )
    return len(items), total, notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("exam_dir", type=Path)
    parser.add_argument(
        "--out", type=Path, required=True, help="the pipeline workspace to write into"
    )
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="export unreviewed problems, for testing only",
    )
    args = parser.parse_args(argv)
    out = args.out.expanduser()
    if (out / "items.txt").exists():
        sys.exit(
            f"{out / 'items.txt'} exists; remove it first so that reviewed edits are not overwritten"
        )
    count, total, notes = export(args.exam_dir.resolve(), out, args.allow_draft)
    for note in notes:
        print(note)
    print(f"{count} items, {total:g} points -> {out / 'items.txt'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
