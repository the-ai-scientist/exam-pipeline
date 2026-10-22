#!/usr/bin/env python3
"""Pilot pipeline for one exam: decompose it, let models answer the questions, grade the answers with another model.

Each step is a command that works on an exam workspace in ~/dslab-private:

    extract     exam PDF -> extracted.txt, and pages/ with --images
    outline     extracted.txt -> outline.txt: the exercises with their pages and points, by an open model on CSCS
    decompose   pages/ or extracted.txt -> items.draft.txt, one exercise per request, by an open model on CSCS
    check       items.txt (your reviewed copy of the draft) -> items.json and questions.json
    solve       questions.json -> answers/<model>/run<k>/<item>.json
    grade       items.json + answers -> grades/<grader>/<model>/run<k>/<item>.json
    report      grades -> report_items.csv and report_summary.csv

The helper commands models, drafts, vision, probe and view are in tools.py, the comparison of decomposers
(decomposer-bench, decomposer-report) in bench.py, and the helpers shared by them in common.py. Console output
never contains exam text. The points printed by grade and report are results and stay private. The commands are
described in docs/steps.md.
"""

import argparse
import hashlib
import re
import sys
import time
from pathlib import Path
from typing import cast

import bench
import exam_items
import images
import prompts
import tools
from common import (ITEM_START_RE, draft_folder, is_almost_empty, items_of_exercise, join_pages, model_list, now,
                    open_workspace, page_count, page_image, parse_json, read_json, require_file, slug, split_pages,
                    strip_fence, strip_thinking, write_csv, write_json)
from llm import DEFAULT_ENV, LLM, Message, ReplyInfo

NO_SCHEMA_HELP = "do not send the JSON schema of the reply (response_format), for servers that do not support it"
TEMPERATURE_HELP = ("sampling temperature; by default none is sent, so the model's recommended settings apply "
                    "(greedy decoding at 0 can make reasoning models loop)")


def cmd_extract(args: argparse.Namespace) -> None:
    from pypdf import PdfReader

    workspace = open_workspace(args.workspace, args.fake)
    pdf = Path(args.pdf).expanduser().resolve()
    pages = [page.extract_text() or "" for page in PdfReader(pdf).pages]
    text = join_pages(enumerate(pages, 1))
    (workspace / "extracted.txt").write_text(text, encoding="utf-8")
    write_json(workspace / "source.json", {
        "pdf": str(pdf), "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
        "pages": len(pages), "extracted": now(),
    })
    print(f"{len(pages)} pages, {sum(len(page.strip()) for page in pages)} characters -> extracted.txt")
    sparse = [n for n, page in enumerate(pages, 1) if is_almost_empty(page)]
    if sparse:
        print(f"Warning: pages {sparse} have almost no text. Check them in the PDF: blank sheets for extra working "
              "are fine, but scanned images or pictures of text cannot be read by this step.")
    if args.images:
        folder = workspace / "pages"
        folder.mkdir(exist_ok=True)
        count = size = 0
        try:
            for number, png_bytes in images.render_pages(pdf, dpi=args.dpi):
                page_image(workspace, number).write_bytes(png_bytes)
                count, size = count + 1, size + len(png_bytes)
        except ImportError:
            sys.exit("Rendering pages needs pypdfium2. Install it with: python -m pip install pypdfium2")
        print(f"{count} page images at {args.dpi} dpi, {size / 1e6:.1f} MB -> pages/")


def add_cost(path: Path, record: dict) -> None:
    """Add one run's cost to a cost record (exercise_<n>.json or outline.json), so that failed runs and later
    passes count as well: requests, seconds, tokens and reasoning are summed over the runs, and the other fields
    describe the latest one."""
    old = read_json(path) if path.exists() else {}
    for key in ("requests", "seconds", "completion_tokens", "reasoning_chars"):
        record[key] = round((old.get(key) or 0) + record[key], 1)
    record["runs"] = (old.get("runs") or 0) + 1
    write_json(path, record)


def exercise_part(spec: str) -> exam_items.Part:
    """Parse a --part value such as '2=5-9' (exercise 2 on pages 5 to 9), '3=10', or '3=8-9:10' with the
    exercise's points; the same syntax as the lines of outline.txt."""
    part = exam_items.parse_part(spec)
    if part is None or not 1 <= part["first_page"] <= part["last_page"]:
        raise argparse.ArgumentTypeError(f"expected EXERCISE=FIRST-LAST, for example 2=5-9, or with the exercise's "
                                         f"points 2=5-9:12, not {spec!r}")
    return part


def retry_messages(messages: list[Message], reply: str, problems: list[str]) -> list[Message]:
    """The conversation for another try: the model's own reply and what was wrong with it, so that the next reply can
    differ (outline and grade)."""
    return messages + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": "Your reply had these problems: " + "; ".join(problems)
         + ". Reply again with corrected JSON only."},
    ]


def ask_outline(llm: LLM, args: argparse.Namespace, text: str,
                pages: int) -> tuple[dict | None, list[str], str, dict]:
    """Ask for the exercises of the exam until the reply passes check_outline. Unless --no-schema is given, the
    request carries OUTLINE_SCHEMA. Returns (outline, problems, last reply, cost): the outline from the last reply
    that listed exercises, with the problems check_outline still finds in it, or None if no reply did. A later
    reply without exercises never replaces an earlier outline that a person could correct. cost counts the
    requests and the tokens and reasoning of the replies that arrived whole."""
    messages = [
        {"role": "system", "content": prompts.OUTLINE_SYSTEM},
        {"role": "user", "content": prompts.outline_user(text)},
    ]
    schema = None if args.no_schema else exam_items.OUTLINE_SCHEMA
    outline: dict | None = None
    outline_problems: list[str] = []
    problems: list[str] = []
    reply = ""
    cost = {"requests": 0, "completion_tokens": 0, "reasoning_chars": 0}
    for attempt in range(1, args.attempts + 1):
        cost["requests"] = attempt
        try:
            reply, info = llm.chat(args.model, messages, "outline", temperature=args.temperature,
                                   max_tokens=args.max_tokens, response_format=schema)
        except Exception as error:
            problems = [f"request failed ({type(error).__name__}: {error})"]
            print(f"attempt {attempt}: {problems[0]}")
            continue
        cost["completion_tokens"] += info["usage"].get("completion_tokens") or 0
        cost["reasoning_chars"] += info["reasoning_chars"]
        cut = f"; cut off at {args.max_tokens} tokens" if info["finish_reason"] == "length" else ""
        print(f"attempt {attempt}: {info['usage'].get('completion_tokens', '?')} tokens written, "
              f"{info['reasoning_chars']} characters of separate reasoning{cut}")
        try:
            candidate = parse_json(strip_thinking(reply))
        except ValueError as error:
            problems = [f"reply is not a JSON object ({error})"]
        else:
            problems = exam_items.check_outline(candidate, pages)
            if exam_items.has_exercises(candidate):
                outline, outline_problems = candidate, problems
        if not problems:
            break
        messages = retry_messages(messages, reply, problems)
    return outline, (outline_problems if outline is not None else problems), reply, cost


def cmd_outline(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    extracted = workspace / "extracted.txt"
    require_file(extracted, "Run extract first.")
    llm = LLM(args.env, args.fake)
    llm.require_cscs(args.model)
    out = workspace / "outline.txt"
    if out.exists() and not args.force:
        sys.exit(f"{out.name} already exists. Use --force to replace it.")
    text = extracted.read_text(encoding="utf-8")
    pages = split_pages(text)
    # Pages with almost no text: blank sheets, pages that hold only a figure, or scanned pages.
    sparse = {n for n, body in pages.items() if is_almost_empty(body)}
    if len(sparse) > len(pages) / 2:
        sys.exit(f"Only {len(pages) - len(sparse)} of {len(pages)} pages have text, so the exam is probably scanned, "
                 "and outline reads only the text. Give the exercises to decompose with --part.")
    started = time.monotonic()
    outline, problems, reply, cost = ask_outline(llm, args, text, len(pages))
    # What the outline cost and whether it succeeded, for comparing decomposers; names and numbers only.
    add_cost(workspace / "outline.json", {
        "model": args.model, "written": outline is not None, "problems": len(problems), **cost,
        "seconds": time.monotonic() - started, "prompt_version": prompts.PREPARE_PROMPT_VERSION, "created": now(),
    })
    failed = workspace / "outline.failed.txt"
    if outline is None:
        if not reply:
            sys.exit(f"No outline: {'; '.join(problems)}. Give the exercises to decompose with --part instead.")
        failed.write_text(reply, encoding="utf-8")
        sys.exit(f"No outline: {'; '.join(problems)}. The last reply is in {failed.name}. Give the exercises to "
                 "decompose with --part instead.")
    failed.unlink(missing_ok=True)
    out.write_text(f"# Drafted by {args.model} on {now()}. Compare it with the exam, correct it if needed, then "
                   f"run decompose without --part.\n{exam_items.format_outline(outline)}", encoding="utf-8")
    # On the console, labels and pages that fail the checks are hidden: a model may have written exam text there.
    print(f"{len(outline['exercises'])} exercises -> {out.name}\n{exam_items.format_outline(outline, hide=True)}",
          end="")
    for problem in problems:
        print(f"  to fix: {problem}")
    if not problems:
        report_uncovered_pages(cast(exam_items.Outline, outline)["exercises"], pages, sparse)


def report_uncovered_pages(exercises: list[exam_items.Part], pages: dict[int, str], sparse: set[int]) -> None:
    """Print the pages that a checked outline leaves out and that a person should look at; sparse are the pages
    with almost no text."""
    covered = {n for part in exercises for n in range(part["first_page"], part["last_page"] + 1)}
    start = min(part["first_page"] for part in exercises)
    end = max(part["last_page"] for part in exercises)
    # Pages with text before the first exercise, other than the cover: instructions, or a missed exercise.
    before = [n for n in pages if 1 < n < start and n not in sparse]
    if before:
        print(f"Pages {before} have text but come before the first exercise. Check that they hold only "
              "instructions and that no exercise is missing.")
    # Pages with text after the first exercise that no exercise covers: formula sheets, or a missed exercise.
    loose = [n for n in pages if n > start and n not in covered and n not in sparse]
    if loose:
        print(f"Pages {loose} have text but belong to no exercise. Check that no exercise is missing "
              "(formula sheets and appendices belong to none).")
    # The model cannot see what is on a page without text. Decompose reads the page images, so a figure on
    # such a page is only lost if the page lies outside every exercise's range.
    silent = [n for n in sorted(sparse) if start < n <= end + 1 and n not in covered]
    if silent:
        print(f"Pages {silent} have almost no text and belong to no exercise. If one of them holds a figure or "
              "part of an exercise, extend that exercise's range in outline.txt; blank pages can stay out.")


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
                   label: str) -> tuple[str, str, str, ReplyInfo]:
    """One decompose request. `user` is the message: one exercise as text or as page images. Returns the
    cleaned draft, a one-line summary (counts only), the raw reply and the ReplyInfo, whose finish reason is
    "stop" when the model ended by itself and "length" when it hit --max-tokens."""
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
    return draft, summary, reply, info


def exercise_parts(args: argparse.Namespace, workspace: Path) -> tuple[list[exam_items.Part], float | None]:
    """The exercises to decompose and the exam's total: from --part and --total-points if --part is given,
    otherwise from outline.txt. --total-points overrides the outline's total. Both are checked the same way, so
    that duplicate labels, pages outside the exam and points that do not add up stop before any request."""
    if args.part:
        outline: dict = {"total_points": args.total_points, "exercises": args.part}
        problems: list[str] = []
        source = "the --part values"
    else:
        path = workspace / "outline.txt"
        if not path.exists():
            sys.exit("No exercises given. Run outline to write outline.txt, or give each exercise with --part.")
        outline, problems = exam_items.parse_outline_text(path.read_text(encoding="utf-8"))
        if args.total_points is not None:
            outline["total_points"] = args.total_points
        source = "outline.txt"
    problems += exam_items.check_outline(outline, page_count(workspace))
    if problems:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problem(s) in {source}; correct them before decomposing.")
    checked = cast(exam_items.Outline, outline)  # check_outline found no problems, so it has this shape
    if not args.part:
        print(f"{len(checked['exercises'])} exercises from outline.txt")
    return checked["exercises"], checked["total_points"]


def report_exercise_points(label: str, items_text: str, points: float | None) -> None:
    """Report an exercise whose items do not add up to its points from the outline or --part. This shows a
    merged, dropped or misread part right after decomposing, and in which exercise it is."""
    if points is None:
        return
    data, _ = exam_items.parse_items_text(items_text)
    found = exam_items.points_of(data["items"])
    if abs(found - points) > 1e-9:
        print(f"exercise {label}: the items add up to {found:g} points, not the exercise's {points:g}")


def exercise_items(draft: str, label: str) -> str:
    """The items of the exercise in a draft, as text, reporting the IDs of other exercises' items that it leaves out."""
    items_text, ignored = items_of_exercise(draft, label)
    if ignored:
        print(f"exercise {label}: left out items {', '.join(ignored)}, which belong to other exercises")
    return items_text


def exercise_message(args: argparse.Namespace, workspace: Path, pages: dict[int, str], label: str, first: int,
                     last: int) -> str | list[dict]:
    """The message of one decompose request: the exercise's page images, or its pages of extracted.txt (pages).
    Exits if a page is missing."""
    numbers = range(first, last + 1)
    if args.images:
        files = [page_image(workspace, n) for n in numbers]
        absent = [n for n, file in zip(numbers, files) if not file.exists()]
        if absent:
            sys.exit(f"exercise {label}: no page images for pages {absent}. Run extract with --images first.")
        return prompts.exercise_images_user(label, first, last, [images.data_url(f.read_bytes()) for f in files])
    absent = [n for n in numbers if n not in pages]
    if absent:
        sys.exit(f"exercise {label}: pages {absent} are not in extracted.txt")
    return prompts.exercise_user(label, first, last, join_pages((n, pages[n]) for n in numbers))


def request_exercise(llm: LLM, args: argparse.Namespace, user: str | list[dict], label: str, first: int,
                     last: int) -> tuple[str, str, bool, dict]:
    """Ask for one exercise's draft until a reply contains its items, for up to --attempts requests. Returns the
    items as text (empty if none came), the last complete reply, whether any reply arrived complete, and what all
    requests cost. A reply that ended by itself without items is cheap to ask again; one cut off at the token
    limit is not, since a second one would cost as much for probably the same result. A reply that stopped early,
    such as an IncompleteReply, is never kept."""
    items_text, reply, answered = "", "", False
    started = time.monotonic()
    cost: dict = {"requests": 0, "completion_tokens": 0, "reasoning_chars": 0, "finish_reason": None}
    for attempt in range(1, args.attempts + 1):
        cost["requests"] = attempt
        try:
            draft, summary, reply, info = ask_decomposer(llm, args, user, label)
        except Exception as error:
            print(f"exercise {label} (pages {first}-{last}): request failed ({type(error).__name__}: {error})")
            if attempt < args.attempts:
                print(f"exercise {label}: asking again")
            continue
        answered = True
        cost["completion_tokens"] += info["usage"].get("completion_tokens") or 0
        cost["reasoning_chars"] += info["reasoning_chars"]
        cost["finish_reason"] = info["finish_reason"]
        print(f"exercise {label} (pages {first}-{last}): {summary}")
        items_text = exercise_items(draft, label)
        if items_text or info["finish_reason"] == "length" or attempt == args.attempts:
            break
        print(f"exercise {label}: no items in the reply, asking again")
    cost["seconds"] = time.monotonic() - started
    return items_text, reply, answered, cost


def decompose_by_exercise(llm: LLM, args: argparse.Namespace, workspace: Path, parts: list[exam_items.Part],
                          total_points: float | None) -> str:
    """Decompose one exercise per request, from its page images or from its pages in extracted.txt. Each
    exercise's items are kept in draft_parts/<model>/, so a rerun only requests the exercises still missing,
    and two models' drafts can be compared. A reply without items is kept as exercise_<n>.failed.txt for
    diagnosis. Returns the combined draft, or exits."""
    pages: dict[int, str] = {}
    if not args.images:
        extracted = workspace / "extracted.txt"
        require_file(extracted, "Run extract first.")
        pages = split_pages(extracted.read_text(encoding="utf-8"))
    folder = draft_folder(workspace, args.model, args.images)
    drafts, missing = [], []
    for part in parts:
        label, first, last = part["label"], part["first_page"], part["last_page"]
        part_file = folder / f"exercise_{slug(label)}.txt"
        failed_file = folder / f"exercise_{slug(label)}.failed.txt"
        cost_file = part_file.with_suffix(".json")
        made = read_json(cost_file) if cost_file.exists() else {}
        if made and (made.get("first_page"), made.get("last_page")) != (first, last):
            # The pages were corrected since: a draft of the old pages, and its cost, no longer belong to this exercise.
            if part_file.exists():
                print(f"exercise {label}: the saved draft was made from pages {made.get('first_page')}-"
                      f"{made.get('last_page')}, not {first}-{last}; requesting it again")
            part_file.unlink(missing_ok=True)
            cost_file.unlink()
        if part_file.exists():
            print(f"exercise {label}: reusing {part_file.relative_to(workspace)} (delete it to request it again)")
            items_text = exercise_items(part_file.read_text(encoding="utf-8"), label)
            drafts.append(items_text)
            report_exercise_points(label, items_text, part["points"])
            continue
        user = exercise_message(args, workspace, pages, label, first, last)
        folder.mkdir(parents=True, exist_ok=True)
        items_text, reply, answered, cost = request_exercise(llm, args, user, label, first, last)
        # What this exercise cost in this run, for comparing decomposers: every request, also when none gave
        # a draft, so that a model that often fails does not look cheap.
        add_cost(cost_file, {"model": args.model, "images": args.images, "first_page": first, "last_page": last,
                             "saved": bool(items_text), **cost, "prompt_version": prompts.PREPARE_PROMPT_VERSION,
                             "created": now()})
        if not items_text:
            missing.append(label)
            if not answered:
                failed_file.unlink(missing_ok=True)  # from an earlier run; it would look like this run's reply
                print(f"exercise {label}: no complete reply, nothing saved")
                continue
            failed_file.write_text(reply, encoding="utf-8")
            lines = [line.strip() for line in reply.splitlines() if line.strip()]
            print(f"exercise {label}: no items in the reply, nothing saved. The reply has {len(lines)} non-empty "
                  f"lines, {len(set(lines))} of them distinct -> {failed_file.relative_to(workspace)}")
            continue
        failed_file.unlink(missing_ok=True)
        part_file.write_text(items_text, encoding="utf-8")
        drafts.append(items_text)
        report_exercise_points(label, items_text, part["points"])
    if missing:
        sys.exit(f"No items for exercise(s) {', '.join(missing)}. Run the same command again to request only those.")
    total = (f"total_points: {total_points:g}" if total_points is not None
             else "# total_points: <the exam's total from its cover page>")
    return f"exam: {workspace.name}\n{total}\n\n" + "\n".join(drafts)


def cmd_decompose(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    out = workspace / "items.draft.txt"
    if out.exists() and not args.force and not args.parts_only:
        sys.exit(f"{out.name} already exists. Use --force to replace it.")
    llm = LLM(args.env, args.fake)
    llm.require_cscs(args.model)
    parts, total_points = exercise_parts(args, workspace)
    draft = decompose_by_exercise(llm, args, workspace, parts, total_points)
    if args.parts_only:
        print(f"{len(parts)} exercise drafts in draft_parts/; items.draft.txt not written (--parts-only)")
        return
    settings = (f"prompt {prompts.PREPARE_PROMPT_VERSION}" + (", thinking off" if args.no_thinking else "")
                + (", page images" if args.images else ""))
    content = f"# Drafted by {args.model} on {now()} ({settings}). Review it before use.\n{draft}\n"
    out.write_text(content, encoding="utf-8")
    data, problems = exam_items.parse_items_text(content)  # same text as the file, so line numbers match check
    problems += exam_items.check_items(data)
    total = exam_items.points_of(data["items"])
    print(f"{len(data['items'])} items, {total:g} points -> {out.name}")
    for problem in problems:
        print(f"  to fix: {problem}")
    print("Compare the draft with the exam PDF, save the corrected version as items.txt, then run check.")


def cmd_check(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    source = workspace / "items.txt"
    require_file(source, "Copy items.draft.txt to items.txt and review it first.")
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
    require_file(workspace / "questions.json", "Run check first.")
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
        messages = retry_messages(messages, reply, problems)
    return None, problems, args.attempts, info


def cmd_grade(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    require_file(workspace / "items.json", "Run check first.")
    items: dict[str, exam_items.Item] = {item["id"]: item for item in read_json(workspace / "items.json")["items"]}
    llm = LLM(args.env, args.fake)
    llm.require_cscs(args.model)
    done = skipped = failed = 0
    solvers = {slug(model) for model in args.solvers or []}
    for path in sorted((workspace / "answers").glob("*/run*/*.json")):
        # By the answer's folder, which solve names after the model, before existing grades are counted, so that
        # other models' grades are not counted and their answers not even read.
        if solvers and path.relative_to(workspace / "answers").parts[0] not in solvers:
            continue
        # Filed by grader first, so that a second grader's grades of the same answers can sit next to them.
        out = workspace / "grades" / slug(args.model) / path.relative_to(workspace / "answers")
        if out.exists():
            skipped += 1
            continue
        answer: exam_items.AnswerFile = read_json(path)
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
    require_file(workspace / "items.json", "Run check first.")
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

    p = sub.add_parser("outline", help="let a model find the exercises in extracted.txt, with their pages and "
                                       "points, and write them to outline.txt for decompose")
    p.add_argument("workspace")
    p.add_argument("--model", required=True,
                   help="a model run by CSCS (CSCS-Inference/...), since the text contains the official solutions")
    p.add_argument("--max-tokens", type=int, default=16000,
                   help="token limit per request, including the model's reasoning (default: %(default)s)")
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--attempts", type=int, default=3,
                   help="requests until the outline passes its checks (default: %(default)s)")
    p.add_argument("--no-schema", action="store_true",
                   help=NO_SCHEMA_HELP)
    p.add_argument("--force", action="store_true", help="replace an existing outline.txt")
    p.set_defaults(func=cmd_outline)

    p = sub.add_parser("decompose", help="let a model draft the items, one exercise per request, from the page "
                                         "images or from extracted.txt")
    p.add_argument("workspace")
    p.add_argument("--model", required=True)
    p.add_argument("--part", action="append", type=exercise_part, metavar="EXERCISE=PAGES[:POINTS]",
                   help="an exercise and its pages, one per exercise, e.g. --part 1=2-5 --part 2=5-9:12 (pages may "
                        "overlap; points are optional); each exercise is one request. Without --part, the "
                        "exercises are read from outline.txt")
    p.add_argument("--images", action="store_true",
                   help="send each exercise's page images instead of its text (needs extract --images and a model "
                        "that reads images, see the vision command)")
    p.add_argument("--total-points", type=float,
                   help="the exam's total from its cover page, written into the draft as total_points, so that "
                        "check can compare it with the sum of the items; replaces the total in outline.txt")
    p.add_argument("--max-tokens", type=int, default=16000, help="token limit per exercise (default: %(default)s)")
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--no-thinking", action="store_true",
                   help="ask the server to switch off the model's reasoning; reasoning counts towards --max-tokens")
    p.add_argument("--attempts", type=int, default=2,
                   help="requests per exercise when a reply ends without items or stops before the model is done "
                        "(default: %(default)s); replies cut off at --max-tokens are not repeated")
    p.add_argument("--force", action="store_true", help="replace an existing items.draft.txt")
    p.add_argument("--parts-only", action="store_true",
                   help="keep each exercise's draft in draft_parts/ but do not combine them into items.draft.txt, so "
                        "that several models can draft the same exam side by side (used by decomposer-bench)")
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
                   help=NO_SCHEMA_HELP)
    p.add_argument("--solvers", type=model_list,
                   help="grade only the answers of these models (comma-separated), for example to let a second "
                        "grader check one model")
    p.set_defaults(func=cmd_grade)

    p = sub.add_parser("report", help="sum up the grades per grader, model and run")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_report)

    tools.add_parsers(sub)
    bench.add_parsers(sub)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
