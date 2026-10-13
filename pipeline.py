#!/usr/bin/env python3
"""Pilot pipeline for one exam: decompose it, let models answer the questions, grade the answers with another model.

Each step is a command that works on an exam workspace in ~/dslab-private:

    extract     exam PDF -> extracted.txt, and pages/ with --images
    decompose   extracted.txt or pages/ -> items.draft.txt, drafted by an open model on CSCS
    check       items.txt (your reviewed copy of the draft) -> items.json and questions.json
    solve       questions.json -> answers/<model>/run<k>/<item>.json
    grade       items.json + answers -> grades/<grader>/<model>/run<k>/<item>.json
    report      grades -> report_items.csv and report_summary.csv

Helper commands:

    models      list the models available on the server
    drafts      compare the exercise drafts of different models by their structure
    vision      check which models read images
    probe       check whether the server accepts the toolkit's requests (Responses interface, PDFs, JSON schemas)
    view        answers -> view/<model>-run<k>.html, with rendered formulas, for checking answers by hand

Console output never contains exam text. The points printed by grade and report are results and stay private.
The commands are described in docs/steps.md.
"""

import argparse
import csv
import hashlib
import json
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import exam_items
import images
import prompts
from llm import DEFAULT_ENV, LLM

SYNCED_FOLDERS = [Path.home() / "Documents", Path.home() / "Desktop"]
PAGE_RE = re.compile(r"^===== page (\d+) =====$", re.MULTILINE)  # page markers written by extract
ITEM_START_RE = re.compile(r"^=== item ", re.MULTILINE | re.IGNORECASE)
TEMPERATURE_HELP = ("sampling temperature; by default none is sent, so the model's recommended settings apply "
                    "(greedy decoding at 0 can make reasoning models loop)")


def open_workspace(path, fake):
    """Resolve the workspace and refuse folders that sync to iCloud, unless running on synthetic data."""
    workspace = Path(path).expanduser().resolve()
    if not fake and any(workspace.is_relative_to(folder.resolve()) for folder in SYNCED_FOLDERS):
        sys.exit(f"Refusing {workspace}: Documents and Desktop sync to iCloud. Use a folder in ~/dslab-private.")
    workspace.mkdir(parents=True, exist_ok=True)
    return workspace


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    """Write through a temporary file, so an interrupted run never leaves half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(name):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def strip_thinking(text):
    """Remove the <think>...</think> block that some reasoning models put before their answer."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def strip_fence(text):
    lines = text.strip().splitlines()
    if lines and lines[0].startswith("```"):
        lines = lines[1:]
    if lines and lines[-1].startswith("```"):
        lines = lines[:-1]
    return "\n".join(lines)


def drop_notes(draft):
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


def parse_json(text):
    """Return the JSON object in a model reply, ignoring a code fence or text around it."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def cmd_models(args):
    for name in LLM(args.env, args.fake).list_models():
        print(name)


VISION_SYSTEM = "You are a careful assistant who reads text in images."
ASK_ONE = "Which number is written in this image? Reply with the digits only."
ASK_SEVERAL = "Each image shows one number. Reply with the numbers in the order of the images, separated by spaces."


def vision_variants():
    """The requests of `vision --detailed`: the original check (question before the image), then the same
    with the image first, as decompose sends it, and three variants that each add one thing decompose
    has: a system message, several images, or a page-sized image. Numbers are random, so they cannot be guessed."""
    numbers = random.sample(range(1000, 10000), 3)
    small = [images.data_url(images.number_png(n)) for n in numbers]
    page = [images.data_url(images.number_page_png(numbers[0]))]
    return [
        ("1 small image, question first", None, small[:1], ASK_ONE, numbers[:1], False),
        ("1 small image, image first", None, small[:1], ASK_ONE, numbers[:1], True),
        ("1 small image, image first, system message", VISION_SYSTEM, small[:1], ASK_ONE, numbers[:1], True),
        ("3 small images, images first", None, small, ASK_SEVERAL, numbers, True),
        ("1 page-sized image with small digits, image first", None, page, ASK_ONE, numbers[:1], True),
    ]


def ask_vision(llm, model, system, urls, question, numbers, images_first=False):
    """One vision request. Returns a short verdict and whether every number was read."""
    messages = [{"role": "system", "content": system}] if system else []
    pictures = [{"type": "image_url", "image_url": {"url": url}} for url in urls]
    text = [{"type": "text", "text": question}]
    messages.append({"role": "user", "content": pictures + text if images_first else text + pictures})
    try:
        reply, info = llm.chat(model, messages, "vision", {"numbers": numbers}, max_tokens=2000, thinking=False)
    except Exception as error:
        return f"no images ({type(error).__name__}: {str(error)[:150]})", False
    answer = strip_thinking(reply)
    expected = " ".join(map(str, numbers))
    digits = re.findall(r"\d{4}", answer.replace(",", "").replace("'", ""))
    if all(str(n) in digits for n in numbers):
        return f"reads images (read {expected} correctly)", True
    if not answer:
        return f"no answer (finish reason: {info['finish_reason']})", False
    return f"accepted the request but did not read {expected}; it replied {answer[:80]!r}", False


def cmd_vision(args):
    """Check which models can read images, using generated pictures of random numbers (no exam content)."""
    llm = LLM(args.env, args.fake)
    available = llm.list_models()
    models = args.models or [m for m in available if m.startswith("CSCS-Inference/")] or available
    for model in models:
        if not args.detailed:
            number = random.randint(1000, 9999)
            verdict, _ = ask_vision(llm, model, None, [images.data_url(images.number_png(number))], ASK_ONE, [number])
            print(f"{model}: {verdict}")
            continue
        for name, system, urls, question, numbers, images_first in vision_variants():
            verdict, _ = ask_vision(llm, model, system, urls, question, numbers, images_first)
            print(f"{model} | {name}: {verdict}")


PROBE_SCHEMA = {"type": "json_schema", "json_schema": {"name": "probe", "strict": True, "schema": {
    "type": "object", "properties": {"number": {"type": "integer"}}, "required": ["number"],
    "additionalProperties": False}}}


def probe_requests(number):
    """The requests of `probe`, all about one random number (no exam content). The first three use the
    Responses interface with the parts the toolkit's scorer sends (input_file with the PDF inline); the
    next two send the same PDFs through the chat interface. One PDF has the number as text, the other only
    as an image, like a scan. The last request asks for a plain reply but requires a JSON schema, so the
    reply is JSON only if the server enforces the schema. Returns (name, interface, content, response_format)."""
    say = f"Reply with the number {number} and nothing else."
    ask = "Which number is written in this PDF? Reply with the digits only."
    pdfs = [("PDF with text", images.data_url(images.number_pdf(number), "application/pdf")),
            ("PDF with the number as an image", images.data_url(images.number_pdf(number, True), "application/pdf"))]
    requests = [("Responses interface, text only", "responses", [{"type": "input_text", "text": say}], None)]
    for name, url in pdfs:
        requests.append((f"Responses interface, {name}", "responses",
                         [{"type": "input_file", "filename": "probe.pdf", "file_data": url},
                          {"type": "input_text", "text": ask}], None))
    for name, url in pdfs:
        requests.append((f"chat interface, {name}", "chat",
                         [{"type": "file", "file": {"filename": "probe.pdf", "file_data": url}},
                          {"type": "text", "text": ask}], None))
    requests.append(("chat interface, JSON schema", "chat", [{"type": "text", "text": say}], PROBE_SCHEMA))
    return requests


def probe_verdict(reply, number, schema):
    """A short verdict on one probe reply."""
    answer = strip_thinking(reply)
    if schema:
        try:
            follows = json.loads(answer) == {"number": number}
        except ValueError:
            follows = False
        return "follows the schema" if follows else f"does not follow the schema; it replied {answer[:80]!r}"
    if str(number) in re.findall(r"\d{4}", answer.replace(",", "").replace("'", "")):
        return f"works (the reply contains {number})"
    if not answer:
        return "no answer"
    return f"accepted the request but did not answer {number}; it replied {answer[:80]!r}"


def cmd_probe(args):
    """Check whether the server accepts what the toolkit's scorer sends, with generated requests (no exam content)."""
    llm = LLM(args.env, args.fake)
    available = llm.list_models()
    models = args.models or [m for m in available if m.startswith("CSCS-Inference/")] or available
    for model in models:
        number = random.randint(1000, 9999)
        for name, interface, content, response_format in probe_requests(number):
            try:
                reply = llm.probe(model, interface, content, {"number": number, "json": bool(response_format)},
                                  response_format)
            except Exception as error:
                verdict = f"error ({type(error).__name__}: {str(error)[:150]})"
            else:
                verdict = probe_verdict(reply, number, bool(response_format))
            print(f"{model} | {name}: {verdict}")


def cmd_extract(args):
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


def split_pages(text):
    """Return {page number: page text} for the text written by extract."""
    pieces = PAGE_RE.split(text)
    return {int(number): body for number, body in zip(pieces[1::2], pieces[2::2])}


def exercise_part(spec):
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


def ask_decomposer(llm, args, user, label=None):
    """One decompose request. `user` is the message: the whole exam text, or one exercise as text or as
    page images. Returns the cleaned draft, a one-line summary (counts only), the raw reply and the
    finish reason ("stop" when the model ended by itself, "length" when it hit --max-tokens)."""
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


def items_of_exercise(draft, label):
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


def decompose_by_exercise(llm, args, workspace, text):
    """Decompose one exercise per request. Each exercise's items are kept in draft_parts/<model>/, so a
    rerun only requests the exercises still missing, and two models' drafts can be compared. A reply
    without items is kept as exercise_<n>.failed.txt for diagnosis. Returns the combined draft, or exits."""
    pages = split_pages(text)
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


def cmd_decompose(args):
    workspace = open_workspace(args.workspace, args.fake)
    out = workspace / "items.draft.txt"
    if out.exists() and not args.force:
        sys.exit(f"{out.name} already exists. Use --force to replace it.")
    if args.images and not args.part:
        sys.exit("--images needs --part: page images are sent one exercise at a time.")
    extracted = (workspace / "extracted.txt").read_text(encoding="utf-8")
    llm = LLM(args.env, args.fake)
    if args.part:
        draft = decompose_by_exercise(llm, args, workspace, extracted)
    else:
        draft, summary, _, _ = ask_decomposer(llm, args, extracted)
        print(f"whole exam: {summary}")
        if not draft.strip():
            sys.exit(f"The model returned no draft ({summary}). Nothing written.")
    settings = (f"prompt {prompts.PROMPT_VERSION}" + (", thinking off" if args.no_thinking else "")
                + (", one request per exercise" if args.part else "") + (", page images" if args.images else ""))
    content = f"# Drafted by {args.model} on {now()} ({settings}). Review it before use.\n{draft}\n"
    out.write_text(content, encoding="utf-8")
    data, problems = exam_items.parse_items_text(content)  # same text as the file, so line numbers match check
    problems += exam_items.check_items(data)
    total = sum(item["max_points"] for item in data["items"] if exam_items.is_number(item["max_points"]))
    print(f"{len(data['items'])} items, {total:g} points -> {out.name}")
    for problem in problems:
        print(f"  to fix: {problem}")
    print("Compare the draft with the exam PDF, save the corrected version as items.txt, then run check.")


def cmd_drafts(args):
    """Compare the exercise drafts of different models by their structure only (numbers, no exam text)."""
    workspace = open_workspace(args.workspace, args.fake)
    files = sorted((workspace / "draft_parts").glob("*/exercise_*.txt"))
    files = [f for f in files if not f.name.endswith(".failed.txt")]
    if not files:
        sys.exit("No exercise drafts yet. Run decompose with --part first.")
    for file in files:
        label = file.stem.removeprefix("exercise_")
        kept, ignored = items_of_exercise(file.read_text(encoding="utf-8"), label)
        data, problems = exam_items.parse_items_text(kept)
        total = sum(item["max_points"] for item in data["items"] if exam_items.is_number(item["max_points"]))
        print(f"{file.parent.name} / {file.stem}: {len(data['items'])} items, {total:g} points"
              + (f", {len(problems)} format problem(s)" if problems else "")
              + (f", left out {', '.join(ignored)} (other exercises)" if ignored else ""))
        for item in data["items"]:
            steps = "+".join(f"{step['points']:g}" for step in item["rubric"]) or "none"
            described = sum(len(step["description"]) for step in item["rubric"])
            formulas = sum(item[name].count("$") for name in ("context", "question", "solution")) // 2
            print(f"  {item['id']}: {item['max_points']:g} points, rubric {steps} ({described} characters), "
                  f"review {'yes' if item['needs_review'] else 'no'}, context {len(item['context'])} / "
                  f"question {len(item['question'])} / solution {len(item['solution'])} characters, "
                  f"{formulas} formulas")


def cmd_check(args):
    workspace = open_workspace(args.workspace, args.fake)
    source = workspace / "items.txt"
    if not source.exists():
        sys.exit("items.txt not found. Copy items.draft.txt to items.txt and review it first.")
    data, problems = exam_items.parse_items_text(source.read_text(encoding="utf-8"))
    problems += exam_items.check_items(data)
    if problems:
        print("\n".join(problems))
        sys.exit(f"{len(problems)} problem(s) in items.txt; nothing written.")
    write_json(workspace / "items.json", data)
    write_json(workspace / "questions.json", exam_items.question_view(data))
    total = sum(item["max_points"] for item in data["items"])
    print(f"{len(data['items'])} items, {total:g} points -> items.json (everything) and questions.json (questions only)")


def cmd_solve(args):
    workspace = open_workspace(args.workspace, args.fake)
    questions = read_json(workspace / "questions.json")["items"]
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
                write_json(out, {
                    "item_id": question["id"], "model": model, "run": run, "course": args.course,
                    "temperature": args.temperature, "max_tokens": args.max_tokens,
                    "prompt_version": prompts.PROMPT_VERSION, "created": now(), "seconds": round(seconds, 1),
                    "finish_reason": info["finish_reason"], "usage": info["usage"],
                    "answer": answer, "raw_reply": reply,
                })
                done += 1
                cut = ", cut off at max_tokens" if info["finish_reason"] == "length" else ""
                print(f"{label}: {len(answer)} characters in {seconds:.0f}s{cut}")
    print(f"{done} answered, {skipped} already there, {failed} failed")


def ask_grader(llm, args, item, answer):
    """Ask the grader until its reply passes check_grade. Unless --no-schema is given, the request carries
    GRADE_SCHEMA, so the server only lets the grader write JSON of the right shape; check_grade still checks
    the points. Returns (grade, problems, attempts, info), where info describes the last request."""
    messages = [
        {"role": "system", "content": prompts.GRADE_SYSTEM},
        {"role": "user", "content": prompts.grade_user(item, answer)},
    ]
    meta = {"step_points": [step["points"] for step in item["rubric"]]}
    schema = None if args.no_schema else exam_items.GRADE_SCHEMA
    problems, info = [], {}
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
        if not problems:
            return grade, [], attempt, info
        # Show the grader its own reply and what was wrong with it, so the next try can differ.
        messages = messages + [
            {"role": "assistant", "content": reply},
            {"role": "user", "content": "Your reply had these problems: " + "; ".join(problems)
             + ". Reply again with corrected JSON only."},
        ]
    return None, problems, args.attempts, info


def cmd_grade(args):
    workspace = open_workspace(args.workspace, args.fake)
    items = {item["id"]: item for item in read_json(workspace / "items.json")["items"]}
    llm = LLM(args.env, args.fake)
    done = skipped = failed = 0
    for path in sorted((workspace / "answers").glob("*/run*/*.json")):
        # Filed by grader first, so that a second grader's grades of the same answers can sit next to them.
        out = workspace / "grades" / slug(args.model) / path.relative_to(workspace / "answers")
        if out.exists():
            skipped += 1
            continue
        answer = read_json(path)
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
        write_json(out, {
            "item_id": answer["item_id"], "solver_model": answer["model"], "run": answer["run"],
            "grader_model": args.model, "grader_temperature": args.temperature, "schema": not args.no_schema,
            "prompt_version": prompts.PROMPT_VERSION, "created": now(),
            "attempts": attempts, "usage": info.get("usage", {}), "reasoning_chars": info.get("reasoning_chars", 0),
            "points": points, "max_points": item["max_points"],
            "flag_for_review": bool(grade.get("flag_for_review")), "grade": grade,
        })
        done += 1
        flag = ", flagged for review" if grade.get("flag_for_review") else ""
        print(f"{label}: {points:g}/{item['max_points']:g} points{flag}")
    print(f"{done} graded, {skipped} already there, {failed} failed")


def cmd_report(args):
    """Sum the points per grader, model and run. grade_linear maps the share of points linearly onto 1-6;
    ETH examiners set their own scale, so treat it as a placeholder."""
    workspace = open_workspace(args.workspace, args.fake)
    items = read_json(workspace / "items.json")["items"]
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
        summary.append({
            "grader_model": key[0], "solver_model": key[1], "run": key[2], "items_graded": f"{len(group)}/{len(items)}",
            "points": points, "max_points": exam_total, "percent": round(100 * share, 1),
            "grade_linear": round((1 + 5 * share) * 4) / 4,
            "flagged": sum(row["flag_for_review"] for row in group),
        })
    write_csv(workspace / "report_summary.csv", summary)
    for row in summary:
        print(f"{row['solver_model']} run{row['run']}, graded by {row['grader_model']}: {row['points']:g}/{exam_total:g} "
              f"points ({row['percent']}%, grade {row['grade_linear']}), {row['items_graded']} items graded, "
              f"{row['flagged']} flagged")
    print("-> report_items.csv and report_summary.csv")


VIEW_HEAD = r"""<!doctype html>
<html><head><meta charset="utf-8"><title>{title}</title>
<style>
body {{ font-family: -apple-system, system-ui, sans-serif; max-width: 52rem; margin: 2rem auto; padding: 0 1rem;
       line-height: 1.5; color: #1d1d1f; background: #fff; }}
h2 {{ border-top: 1px solid #ccc; padding-top: 1rem; }}
.text {{ white-space: pre-wrap; }}
.answer {{ white-space: pre-wrap; border-left: 4px solid #4a7bd0; padding-left: 1rem; }}
.note {{ color: #a33; }}
details {{ margin: 0.75rem 0; }} summary {{ cursor: pointer; font-weight: 600; }}
</style>
<script>
window.MathJax = {{tex: {{inlineMath: [['$', '$'], ['\\(', '\\)']], displayMath: [['$$', '$$'], ['\\[', '\\]']],
                          processEscapes: true}}}};
</script>
<script async src="https://cdn.jsdelivr.net/npm/mathjax@3.2.2/es5/tex-chtml.js"></script>
</head><body>
<h1>{title}</h1>
<p>{intro}</p>
"""


def cmd_view(args):
    """Write an HTML page with one model's answers next to the questions, official solutions and rubrics, with
    the formulas rendered by MathJax in the browser, for checking answers by hand. The page stays in the
    workspace; the browser only downloads the MathJax script. The graders' points are left out unless --grades
    is given, so that the answers can be checked blind first."""
    from html import escape

    workspace = open_workspace(args.workspace, args.fake)
    items = read_json(workspace / "items.json")["items"]
    solver = slug(args.solver)
    folder = workspace / "answers" / solver / f"run{args.run}"
    graders = sorted(p for p in (workspace / "grades").glob("*") if (p / solver).is_dir()) if args.grades else []
    title = f"Answers of {args.solver}, run {args.run}"
    intro = ("The solution, the rubric" + (" and the grades" if graders else "")
             + " of each item are folded; click to open them.")
    parts = [VIEW_HEAD.format(title=escape(title), intro=intro)]
    shown = 0
    for item in items:
        path = folder / f"{slug(item['id'])}.json"
        if not path.exists():
            continue
        answer = read_json(path)
        shown += 1
        parts.append(f"<h2>Item {escape(item['id'])} ({item['max_points']:g} points)</h2>")
        if item["context"]:
            parts.append(f"<div class='text'>{escape(item['context'])}</div>")
        parts.append(f"<p class='text'><b>Question.</b> {escape(item['question'])}</p>")
        cut = " <span class='note'>(cut off at the token limit)</span>" if answer.get("finish_reason") == "length" else ""
        parts.append(f"<p><b>Answer</b>{cut}</p><div class='answer'>{escape(answer['answer'])}</div>")
        parts.append(f"<details><summary>Official solution</summary><div class='text'>{escape(item['solution'])}</div>"
                     "</details>")
        steps = "".join(f"<li>{step['points']:g} | {escape(step['description'])}</li>" for step in item["rubric"])
        parts.append(f"<details><summary>Rubric</summary><ol>{steps}</ol></details>")
        for grader in graders:
            grade_path = grader / solver / f"run{args.run}" / path.name
            if grade_path.exists():
                grade = read_json(grade_path)
                reasons = "".join(f"<li>{step['awarded']:g} | {escape(step['reason'])}</li>"
                                  for step in grade["grade"]["steps"])
                parts.append(f"<details><summary>Grade by {escape(grade['grader_model'])}: {grade['points']:g} of "
                             f"{grade['max_points']:g}</summary><ol>{reasons}</ol></details>")
    if not shown:
        sys.exit(f"No answers in {folder}.")
    out = workspace / "view" / f"{solver}-run{args.run}{'-grades' if graders else ''}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(parts) + "\n</body></html>\n", encoding="utf-8")
    print(f"{shown} answers -> {out}")


def model_list(text):
    return [name.strip() for name in text.split(",") if name.strip()]


def main(argv=None):
    parser = argparse.ArgumentParser(description="Pilot pipeline: decompose an exam, solve it with models, grade the answers.")
    parser.add_argument("--env", default=str(DEFAULT_ENV),
                        help="file with API_BASE_URL and SWISSAI_RESEARCH_API_KEY (default: %(default)s)")
    parser.add_argument("--fake", action="store_true",
                        help="use canned synthetic replies instead of real models, for testing")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("models", help="list the models on the endpoint").set_defaults(func=cmd_models)

    p = sub.add_parser("vision", help="check which models can read images (sends a generated picture of a number)")
    p.add_argument("--models", type=model_list, help="comma-separated model names (default: all CSCS-Inference models)")
    p.add_argument("--detailed", action="store_true",
                   help="also try a system message, three images in one request and a page-sized image")
    p.set_defaults(func=cmd_vision)

    p = sub.add_parser("probe", help="check whether the server accepts what the toolkit's scorer sends: the Responses "
                                     "interface, PDF files and JSON schemas (generated requests, no exam content)")
    p.add_argument("--models", type=model_list, help="comma-separated model names (default: all CSCS-Inference models)")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("extract", help="extract the text of the exam PDF")
    p.add_argument("workspace")
    p.add_argument("--pdf", required=True)
    p.add_argument("--images", action="store_true", help="also render each page as a PNG into pages/ (needs pypdfium2)")
    p.add_argument("--dpi", type=int, default=150, help="resolution of the page images (default: %(default)s)")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("decompose", help="let a model draft the items from extracted.txt")
    p.add_argument("workspace")
    p.add_argument("--model", required=True)
    p.add_argument("--max-tokens", type=int, default=16000)
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--no-thinking", action="store_true",
                   help="ask the server to switch off the model's reasoning; reasoning counts towards --max-tokens")
    p.add_argument("--images", action="store_true",
                   help="send each exercise's page images instead of its text (needs extract --images, --part "
                        "and a model that reads images, see the vision command)")
    p.add_argument("--total-points", type=float,
                   help="the exam's total from its cover page; with --part, the draft gets it as total_points, "
                        "so that check can compare it with the sum of the items")
    p.add_argument("--attempts", type=int, default=2,
                   help="requests per exercise when a reply ends without items (default: %(default)s); "
                        "replies cut off at --max-tokens are not repeated")
    p.add_argument("--part", action="append", type=exercise_part, metavar="EXERCISE=PAGES",
                   help="decompose one exercise per request, e.g. --part 1=2-5 --part 2=5-9 (pages may overlap); "
                        "--max-tokens then applies to each exercise")
    p.add_argument("--force", action="store_true", help="replace an existing items.draft.txt")
    p.set_defaults(func=cmd_decompose)

    p = sub.add_parser("drafts", help="compare the exercise drafts of different models by structure (no exam text)")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_drafts)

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
    p.add_argument("--max-tokens", type=int, default=4000)
    p.add_argument("--no-schema", action="store_true",
                   help="do not send the JSON schema of the reply (response_format), for servers that do not support it")
    p.add_argument("--solvers", type=model_list,
                   help="grade only the answers of these models (comma-separated), for example to let a second "
                        "grader check one model")
    p.set_defaults(func=cmd_grade)

    p = sub.add_parser("report", help="sum up the grades per model and run")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("view", help="write an HTML page with one model's answers, the questions, solutions and "
                                    "rubrics, with rendered formulas, for checking answers by hand")
    p.add_argument("workspace")
    p.add_argument("--solver", required=True, help="the model whose answers to show")
    p.add_argument("--run", type=int, default=1)
    p.add_argument("--grades", action="store_true",
                   help="also show the graders' points and reasons (leave it out to check the answers blind)")
    p.set_defaults(func=cmd_view)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
