#!/usr/bin/env python3
"""Pilot pipeline for one exam: decompose it, let models answer the questions, grade the answers with another model.

Each step is a command that works on an exam workspace in ~/dslab-private:

    extract     exam PDF -> extracted.txt, and pages/ with --images
    decompose   pages/ or extracted.txt -> items.draft.txt, one exercise per request, by an open model on CSCS
    check       items.txt (your reviewed copy of the draft) -> items.json and questions.json
    solve       questions.json -> answers/<model>/run<k>/<item>.json
    grade       items.json + answers -> grades/<grader>/<model>/run<k>/<item>.json
    report      grades -> report_items.csv and report_summary.csv

The helper commands models, drafts, vision, probe and view are in tools.py, and the helpers shared by both
files in common.py. Console output never contains exam text. The points printed by grade and report are
results and stay private. The commands are described in docs/steps.md.
"""

import argparse
import hashlib
import re
import sys
import time
from pathlib import Path
from typing import cast

import exam_items
import images
import prompts
import tools
from common import (ITEM_START_RE, items_of_exercise, model_list, now, open_workspace, parse_json, read_json, slug,
                    strip_fence, strip_thinking, write_csv, write_json)
from llm import DEFAULT_ENV, LLM, ReplyInfo

PAGE_RE = re.compile(r"^===== page (\d+) =====$", re.MULTILINE)  # page markers written by extract
TEMPERATURE_HELP = ("sampling temperature; by default none is sent, so the model's recommended settings apply "
                    "(greedy decoding at 0 can make reasoning models loop)")


def cmd_extract(args: argparse.Namespace) -> None:
    from pypdf import PdfReader

    workspace = open_workspace(args.workspace, args.fake)
    pdf = Path(args.pdf).expanduser().resolve()
    pages = [page.extract_text() or "" for page in PdfReader(pdf).pages]
    text = "".join(f"\n===== page {n} =====\n{page}" for n, page in enumerate(pages, 1))
    (workspace / "extracted.txt").write_text(text, encoding="utf-8")
    write_json(workspace / "source.json", {
        "pdf": str(pdf), "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
        "pages": len(pages), "extracted": now(),
    })
    print(f"{len(pages)} pages, {sum(len(page.strip()) for page in pages)} characters -> extracted.txt")
    sparse = [n for n, page in enumerate(pages, 1) if len(page.strip()) < 50]
    if sparse:
        print(f"Warning: pages {sparse} have almost no text. Check them in the PDF: blank sheets for extra working "
              "are fine, but scanned images or pictures of text cannot be read by this step.")
    if args.images:
        folder = workspace / "pages"
        folder.mkdir(exist_ok=True)
        count = size = 0
        try:
            for number, png_bytes in images.render_pages(pdf, dpi=args.dpi):
                (folder / f"page_{number:02d}.png").write_bytes(png_bytes)
                count, size = count + 1, size + len(png_bytes)
        except ImportError:
            sys.exit("Rendering pages needs pypdfium2. Install it with: python -m pip install pypdfium2")
        print(f"{count} page images at {args.dpi} dpi, {size / 1e6:.1f} MB -> pages/")


def split_pages(text: str) -> dict[int, str]:
    """Return {page number: page text} for the text written by extract."""
    pieces = PAGE_RE.split(text)
    return {int(number): body for number, body in zip(pieces[1::2], pieces[2::2])}


def exercise_part(spec: str) -> tuple[str, int, int]:
    """Parse a --part value such as '2=5-9' (exercise 2 on pages 5 to 9) or '3=10'."""
    label, sep, pages = (piece.strip() for piece in spec.partition("="))
    first, _, last = pages.partition("-")
    try:
        first, last = int(first), int(last or first)
    except ValueError:
        first = last = 0
    if not sep or not label or " " in label or not 1 <= first <= last:
        raise argparse.ArgumentTypeError(f"expected EXERCISE=FIRST-LAST, for example 2=5-9, not {spec!r}")
    return label, first, last


def drop_notes(draft: str) -> tuple[str, int]:
    """Remove notes a model wrote before the draft itself. Keeps everything from the first item line
    and rebuilds the two header lines from their last occurrence before it, since a model sometimes
    glues them to the end of its notes. Returns the cleaned draft and the number of characters removed."""
    first_item = ITEM_START_RE.search(draft)
    if not first_item:
        return draft, 0
    head, body = draft[:first_item.start()], draft[first_item.start():]
    exam = re.findall(r"exam:[ \t]*(.+)", head)
    total = re.findall(r"total_points:[ \t]*([0-9.]+)", head)
    header = (f"exam: {exam[-1].strip()}\n" if exam else "") + (f"total_points: {total[-1]}\n" if total else "")
    removed = len(head.strip()) - len(header.strip())
    return header + "\n" + body, max(removed, 0)


def ask_decomposer(llm: LLM, args: argparse.Namespace, user: str | list[dict],
                   label: str) -> tuple[str, str, str, str | None]:
    """One decompose request. `user` is the message: one exercise as text or as page images. Returns the
    cleaned draft, a one-line summary (counts only), the raw reply and the finish reason ("stop" when the
    model ended by itself, "length" when it hit --max-tokens)."""
    system = prompts.DECOMPOSE_IMAGES_SYSTEM if args.images else prompts.DECOMPOSE_SYSTEM
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    reply, info = llm.chat(args.model, messages, "decompose", {"exercise": label},
                           temperature=args.temperature, max_tokens=args.max_tokens, thinking=not args.no_thinking)
    draft, removed = drop_notes(strip_fence(strip_thinking(reply)))
    summary = (f"{info['usage'].get('completion_tokens', '?')} tokens written, {info['reasoning_chars']} characters "
               f"of separate reasoning, {removed} characters of notes removed")
    if info["finish_reason"] == "length":
        summary += f"; cut off at {args.max_tokens} tokens"
    if not draft.strip() and info["finish_reason"] == "length":
        summary += f" (it used all {args.max_tokens} tokens before answering)"
    return draft, summary, reply, info["finish_reason"]


def decompose_by_exercise(llm: LLM, args: argparse.Namespace, workspace: Path) -> str:
    """Decompose one exercise per request, from its page images or from its pages in extracted.txt. Each
    exercise's items are kept in draft_parts/<model>/, so a rerun only requests the exercises still missing,
    and two models' drafts can be compared. A reply without items is kept as exercise_<n>.failed.txt for
    diagnosis. Returns the combined draft, or exits."""
    pages: dict[int, str] = {}
    if not args.images:
        extracted = workspace / "extracted.txt"
        if not extracted.exists():
            sys.exit("extracted.txt not found. Run extract first.")
        pages = split_pages(extracted.read_text(encoding="utf-8"))
    folder = workspace / "draft_parts" / (slug(args.model) + ("-images" if args.images else ""))
    drafts, missing = [], []
    for label, first, last in args.part:
        part_file = folder / f"exercise_{slug(label)}.txt"
        failed_file = folder / f"exercise_{slug(label)}.failed.txt"
        if part_file.exists():
            print(f"exercise {label}: reusing {part_file.relative_to(workspace)} (delete it to request it again)")
            items_text, ignored = items_of_exercise(part_file.read_text(encoding="utf-8"), label)
            if ignored:
                print(f"exercise {label}: left out items {', '.join(ignored)}, which belong to other exercises")
            drafts.append(items_text)
            continue
        numbers = range(first, last + 1)
        if args.images:
            files = [workspace / "pages" / f"page_{n:02d}.png" for n in numbers]
            absent = [n for n, file in zip(numbers, files) if not file.exists()]
            if absent:
                sys.exit(f"exercise {label}: no page images for pages {absent}. Run extract with --images first.")
            user = prompts.exercise_images_user(label, first, last, [images.data_url(f.read_bytes()) for f in files])
        else:
            absent = [n for n in numbers if n not in pages]
            if absent:
                sys.exit(f"exercise {label}: pages {absent} are not in extracted.txt")
            part_text = "".join(f"\n===== page {n} =====\n{pages[n]}" for n in numbers)
            user = prompts.exercise_user(label, first, last, part_text)
        folder.mkdir(parents=True, exist_ok=True)
        for attempt in range(1, args.attempts + 1):
            draft, summary, reply, finish = ask_decomposer(llm, args, user, label)
            print(f"exercise {label} (pages {first}-{last}): {summary}")
            items_text, ignored = items_of_exercise(draft, label)
            if ignored:
                print(f"exercise {label}: left out items {', '.join(ignored)}, which belong to other exercises")
            # A reply that ended by itself without items is cheap to ask again; one cut off at the token
            # limit would cost as much again for probably the same result.
            if items_text or finish == "length" or attempt == args.attempts:
                break
            print(f"exercise {label}: no items in the reply, asking again")
        if not items_text:
            missing.append(label)
            failed_file.write_text(reply, encoding="utf-8")
            lines = [line.strip() for line in reply.splitlines() if line.strip()]
            print(f"exercise {label}: no items in the reply, nothing saved. The reply has {len(lines)} non-empty "
                  f"lines, {len(set(lines))} of them distinct -> {failed_file.relative_to(workspace)}")
            continue
        failed_file.unlink(missing_ok=True)
        part_file.write_text(items_text, encoding="utf-8")
        drafts.append(items_text)
    if missing:
        sys.exit(f"No items for exercise(s) {', '.join(missing)}. Run the same command again to request only those.")
    total = (f"total_points: {args.total_points:g}" if args.total_points is not None
             else "# total_points: <the exam's total from its cover page>")
    return f"exam: {workspace.name}\n{total}\n\n" + "\n".join(drafts)


def cmd_decompose(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    out = workspace / "items.draft.txt"
    if out.exists() and not args.force:
        sys.exit(f"{out.name} already exists. Use --force to replace it.")
    draft = decompose_by_exercise(LLM(args.env, args.fake), args, workspace)
    settings = (f"prompt {prompts.PROMPT_VERSION}" + (", thinking off" if args.no_thinking else "")
                + (", page images" if args.images else ""))
    content = f"# Drafted by {args.model} on {now()} ({settings}). Review it before use.\n{draft}\n"
    out.write_text(content, encoding="utf-8")
    data, problems = exam_items.parse_items_text(content)  # same text as the file, so line numbers match check
    problems += exam_items.check_items(data)
    total = sum(item["max_points"] for item in data["items"] if exam_items.is_number(item["max_points"]))
    print(f"{len(data['items'])} items, {total:g} points -> {out.name}")
    for problem in problems:
        print(f"  to fix: {problem}")
    print("Compare the draft with the exam PDF, save the corrected version as items.txt, then run check.")


def cmd_check(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    source = workspace / "items.txt"
    if not source.exists():
        sys.exit("items.txt not found. Copy items.draft.txt to items.txt and review it first.")
    data, problems = exam_items.parse_items_text(source.read_text(encoding="utf-8"))
    problems += exam_items.check_items(data)
    if problems:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problem(s) in items.txt; nothing written.")
    checked = cast(exam_items.ExamItems, data)  # check_items found no problems, so data has this shape
    write_json(workspace / "items.json", checked)
    write_json(workspace / "questions.json", exam_items.question_view(checked))
    total = sum(item["max_points"] for item in checked["items"])
    print(f"{len(data['items'])} items, {total:g} points -> items.json (everything) and questions.json (questions only)")


def cmd_solve(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    questions: list[exam_items.Question] = read_json(workspace / "questions.json")["items"]
    extra = sorted({key for question in questions for key in question} - set(exam_items.QUESTION_FIELDS))
    if extra:
        sys.exit(f"questions.json has fields {extra} that models under test must not see. Run check again.")
    llm = LLM(args.env, args.fake)
    system = prompts.SOLVE_SYSTEM.format(course=args.course)
    done = skipped = failed = 0
    for model in args.models:
        for run in range(1, args.runs + 1):
            for question in questions:
                out = workspace / "answers" / slug(model) / f"run{run}" / f"{slug(question['id'])}.json"
                label = f"{model} run{run} {question['id']}"
                if out.exists():
                    skipped += 1
                    continue
                messages = [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompts.solve_user(question)},
                ]
                start = time.monotonic()
                try:
                    reply, info = llm.chat(model, messages, "solve", {"item_id": question["id"]},
                                           temperature=args.temperature, max_tokens=args.max_tokens)
                except Exception as error:  # keep going; a rerun retries what is missing
                    failed += 1
                    print(f"{label}: request failed ({type(error).__name__}: {error})")
                    continue
                seconds = time.monotonic() - start
                answer = strip_thinking(reply)
                record: exam_items.AnswerFile = {
                    "item_id": question["id"], "model": model, "run": run, "course": args.course,
                    "temperature": args.temperature, "max_tokens": args.max_tokens,
                    "prompt_version": prompts.PROMPT_VERSION, "created": now(), "seconds": round(seconds, 1),
                    "finish_reason": info["finish_reason"], "usage": info["usage"],
                    "answer": answer, "raw_reply": reply,
                }
                write_json(out, record)
                done += 1
                cut = ", cut off at max_tokens" if info["finish_reason"] == "length" else ""
                print(f"{label}: {len(answer)} characters in {seconds:.0f}s{cut}")
    print(f"{done} answered, {skipped} already there, {failed} failed")


def ask_grader(llm: LLM, args: argparse.Namespace, item: exam_items.Item,
               answer: str) -> tuple[exam_items.Grade | None, list[str], int, ReplyInfo]:
    """Ask the grader until its reply passes check_grade. Unless --no-schema is given, the request carries
    GRADE_SCHEMA, so the server only lets the grader write JSON of the right shape; check_grade still checks
    the points. Returns (grade, problems, attempts, info), where info describes the last request."""
    messages = [
        {"role": "system", "content": prompts.GRADE_SYSTEM},
        {"role": "user", "content": prompts.grade_user(item, answer)},
    ]
    meta = {"step_points": [step["points"] for step in item["rubric"]]}
    schema = None if args.no_schema else exam_items.GRADE_SCHEMA
    problems: list[str] = []
    info: ReplyInfo = {"usage": {}, "finish_reason": None, "reasoning_chars": 0}  # until a request succeeds
    for attempt in range(1, args.attempts + 1):
        try:
            reply, info = llm.chat(args.model, messages, "grade", meta, temperature=args.temperature,
                                   max_tokens=args.max_tokens, response_format=schema)
        except Exception as error:
            problems = [f"request failed ({type(error).__name__}: {error})"]
            continue
        try:
            grade = parse_json(strip_thinking(reply))
            problems = exam_items.check_grade(grade, item)
        except ValueError as error:
            problems = [f"reply is not valid JSON ({error})"]
        except (KeyError, TypeError, AttributeError) as error:
            problems = [f"reply does not have the expected structure ({type(error).__name__})"]
        if not problems:  # check_grade accepted the reply, so it has the shape of Grade
            return cast(exam_items.Grade, grade), [], attempt, info
        # Show the grader its own reply and what was wrong with it, so the next try can differ.
        messages = messages + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": "Your reply had these problems: " + "; ".join(problems)
             + ". Reply again with corrected JSON only."},
        ]
    return None, problems, args.attempts, info


def cmd_grade(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    items: dict[str, exam_items.Item] = {item["id"]: item for item in read_json(workspace / "items.json")["items"]}
    llm = LLM(args.env, args.fake)
    done = skipped = failed = 0
    for path in sorted((workspace / "answers").glob("*/run*/*.json")):
        # Filed by grader first, so that a second grader's grades of the same answers can sit next to them.
        out = workspace / "grades" / slug(args.model) / path.relative_to(workspace / "answers")
        if out.exists():
            skipped += 1
            continue
        answer: exam_items.AnswerFile = read_json(path)
        if args.solvers and answer["model"] not in args.solvers:
            continue
        label = f"{answer['model']} run{answer['run']} {answer['item_id']}"
        item = items.get(answer["item_id"])
        if item is None:
            print(f"{label}: item not in items.json, skipped")
            continue
        if answer["model"] == args.model:
            print(f"{label}: warning, the grader is grading its own answer")
        grade, problems, attempts, info = ask_grader(llm, args, item, answer["answer"])
        if grade is None:
            failed += 1
            print(f"{label}: no valid grade after {attempts} attempts: {'; '.join(problems)}")
            continue
        points = sum(step["awarded"] for step in grade["steps"])
        record: exam_items.GradeFile = {
            "item_id": answer["item_id"], "solver_model": answer["model"], "run": answer["run"],
            "grader_model": args.model, "grader_temperature": args.temperature, "schema": not args.no_schema,
            "prompt_version": prompts.PROMPT_VERSION, "created": now(),
            "attempts": attempts, "usage": info["usage"], "reasoning_chars": info["reasoning_chars"],
            "points": points, "max_points": item["max_points"],
            "flag_for_review": bool(grade.get("flag_for_review")), "grade": grade,
        }
        write_json(out, record)
        done += 1
        flag = ", flagged for review" if grade.get("flag_for_review") else ""
        print(f"{label}: {points:g}/{item['max_points']:g} points{flag}")
    print(f"{done} graded, {skipped} already there, {failed} failed")


def cmd_report(args: argparse.Namespace) -> None:
    """Sum the points per grader, model and run. grade_linear maps the share of points linearly onto 1-6;
    ETH examiners set their own scale, so treat it as a placeholder. A grader that has not graded every item
    of a model's run gets no percentage or grade, since a share of the whole exam would look like a low score."""
    workspace = open_workspace(args.workspace, args.fake)
    items: list[exam_items.Item] = read_json(workspace / "items.json")["items"]
    exam_total = sum(item["max_points"] for item in items)
    fields = ("grader_model", "solver_model", "run", "item_id", "points", "max_points", "flag_for_review")
    rows = [{field: read_json(path)[field] for field in fields}
            for path in sorted((workspace / "grades").glob("*/*/run*/*.json"))]
    if not rows:
        sys.exit("No grades yet. Run grade first.")
    write_csv(workspace / "report_items.csv", rows)
    summary = []
    for key in sorted({(row["grader_model"], row["solver_model"], row["run"]) for row in rows}):
        group = [row for row in rows if (row["grader_model"], row["solver_model"], row["run"]) == key]
        points = sum(row["points"] for row in group)
        share = points / exam_total
        complete = len(group) == len(items)
        summary.append({
            "grader_model": key[0], "solver_model": key[1], "run": key[2], "items_graded": f"{len(group)}/{len(items)}",
            "points": points, "max_points": exam_total,
            "percent": round(100 * share, 1) if complete else "",
            "grade_linear": round((1 + 5 * share) * 4) / 4 if complete else "",
            "flagged": sum(row["flag_for_review"] for row in group),
        })
    write_csv(workspace / "report_summary.csv", summary)
    for row in summary:
        result = (f"{row['points']:g}/{exam_total:g} points ({row['percent']}%, grade {row['grade_linear']})"
                  if row["percent"] != "" else f"incomplete, {row['points']:g} points so far")
        print(f"{row['solver_model']} run{row['run']}, graded by {row['grader_model']}: {result}, "
              f"{row['items_graded']} items graded, {row['flagged']} flagged")
    print("-> report_items.csv and report_summary.csv")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Pilot pipeline: decompose an exam, solve it with models, grade the answers.")
    parser.add_argument("--env", default=str(DEFAULT_ENV),
                        help="file with API_BASE_URL and SWISSAI_RESEARCH_API_KEY (default: %(default)s)")
    parser.add_argument("--fake", action="store_true",
                        help="use canned synthetic replies instead of real models, for testing")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("extract", help="extract the text of the exam PDF")
    p.add_argument("workspace")
    p.add_argument("--pdf", required=True)
    p.add_argument("--images", action="store_true", help="also render each page as a PNG into pages/ (needs pypdfium2)")
    p.add_argument("--dpi", type=int, default=150, help="resolution of the page images (default: %(default)s)")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("decompose", help="let a model draft the items, one exercise per request, from the page "
                                         "images or from extracted.txt")
    p.add_argument("workspace")
    p.add_argument("--model", required=True)
    p.add_argument("--part", action="append", required=True, type=exercise_part, metavar="EXERCISE=PAGES",
                   help="an exercise and its pages, one per exercise, e.g. --part 1=2-5 --part 2=5-9 (pages may "
                        "overlap); each exercise is one request")
    p.add_argument("--images", action="store_true",
                   help="send each exercise's page images instead of its text (needs extract --images and a model "
                        "that reads images, see the vision command)")
    p.add_argument("--total-points", type=float,
                   help="the exam's total from its cover page, written into the draft as total_points, so that "
                        "check can compare it with the sum of the items")
    p.add_argument("--max-tokens", type=int, default=16000, help="token limit per exercise (default: %(default)s)")
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--no-thinking", action="store_true",
                   help="ask the server to switch off the model's reasoning; reasoning counts towards --max-tokens")
    p.add_argument("--attempts", type=int, default=2,
                   help="requests per exercise when a reply ends without items (default: %(default)s); "
                        "replies cut off at --max-tokens are not repeated")
    p.add_argument("--force", action="store_true", help="replace an existing items.draft.txt")
    p.set_defaults(func=cmd_decompose)

    p = sub.add_parser("check", help="validate items.txt and write items.json and questions.json")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("solve", help="let the models under test answer questions.json")
    p.add_argument("workspace")
    p.add_argument("--models", required=True, type=model_list, help="comma-separated model names")
    p.add_argument("--course", required=True, help="course name given to the models, e.g. 'Advanced Machine Learning'")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--max-tokens", type=int, default=8000)
    p.set_defaults(func=cmd_solve)

    p = sub.add_parser("grade", help="grade every answer with the grader model")
    p.add_argument("workspace")
    p.add_argument("--model", required=True)
    p.add_argument("--attempts", type=int, default=3)
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--max-tokens", type=int, default=16000,
                   help="token limit per request, including the grader's reasoning (default: %(default)s)")
    p.add_argument("--no-schema", action="store_true",
                   help="do not send the JSON schema of the reply (response_format), for servers that do not support it")
    p.add_argument("--solvers", type=model_list,
                   help="grade only the answers of these models (comma-separated), for example to let a second "
                        "grader check one model")
    p.set_defaults(func=cmd_grade)

    p = sub.add_parser("report", help="sum up the grades per grader, model and run")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_report)

    tools.add_parsers(sub)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
