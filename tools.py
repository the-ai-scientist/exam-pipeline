"""Helper commands of the pipeline, registered by add_parsers:

    models      list the models available on the server
    drafts      compare the exercise drafts of different models by their structure
    vision      check which models read images
    probe       check whether the server accepts the toolkit's requests (Responses interface, PDFs, JSON schemas)
    view        answers -> view/<model>-run<k>.html, with rendered formulas, for checking answers by hand
    decomposer-bench   compare models as decomposer (outline and decompose) on copies of several exams, in parallel
    decomposer-report  score and rank them -> results/*.csv and charts

vision and probe send only generated pictures and PDFs of random numbers, never exam content. decomposer-bench runs
outline and decompose, which send the exam with its solutions, so it accepts only models run by CSCS. It compares how
well models prepare an exam, not how well they answer it, which is what the benchmark itself measures.
"""

import argparse
import difflib
import json
import random
import re
import shutil
import signal
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from html import escape
from pathlib import Path

import exam_items
import figures
import images
from common import (items_of_exercise, model_list, now, open_workspace, page_count, read_json, require_file, slug,
                    strip_thinking, write_csv, write_json)
from llm import CSCS_PREFIX, LLM, IncompleteReply

PIPELINE = Path(__file__).resolve().parent / "pipeline.py"


def cmd_models(args: argparse.Namespace) -> None:
    for name in LLM(args.env, args.fake).list_models():
        print(name)


def cmd_drafts(args: argparse.Namespace) -> None:
    """Compare the exercise drafts of different models by their structure only (numbers, no exam text)."""
    workspace = open_workspace(args.workspace, args.fake)
    files = sorted((workspace / "draft_parts").glob("*/exercise_*.txt"))
    files = [f for f in files if not f.name.endswith(".failed.txt")]
    if not files:
        sys.exit("No exercise drafts yet. Run decompose first.")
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


VISION_SYSTEM = "You are a careful assistant who reads text in images."
ASK_ONE = "Which number is written in this image? Reply with the digits only."
ASK_SEVERAL = "Each image shows one number. Reply with the numbers in the order of the images, separated by spaces."

# One request of `vision --detailed`: (name, system message or None, image URLs, question, numbers shown, images first)
VisionRequest = tuple[str, str | None, list[str], str, list[int], bool]


def vision_variants() -> list[VisionRequest]:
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


def ask_vision(llm: LLM, model: str, system: str | None, urls: list[str], question: str, numbers: list[int],
               images_first: bool = False) -> tuple[str, bool]:
    """One vision request. Returns a short verdict and whether every number was read."""
    messages: list[dict] = [{"role": "system", "content": system}] if system else []
    pictures = [{"type": "image_url", "image_url": {"url": url}} for url in urls]
    text = [{"type": "text", "text": question}]
    messages.append({"role": "user", "content": pictures + text if images_first else text + pictures})
    try:
        reply, info = llm.chat(model, messages, "vision", {"numbers": numbers}, max_tokens=2000, thinking=False)
    except IncompleteReply as error:  # the model may read images; its reply just did not arrive whole
        return f"reply stopped early ({error})", False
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


def cmd_vision(args: argparse.Namespace) -> None:
    """Check which models can read images, using generated pictures of random numbers (no exam content)."""
    llm = LLM(args.env, args.fake)
    available = llm.list_models()
    models = args.models or [m for m in available if m.startswith(CSCS_PREFIX)] or available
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

# One request of `probe`: (name, interface "responses" or "chat", the parts of the message, response_format or None)
ProbeRequest = tuple[str, str, list[dict], dict | None]


def probe_requests(number: int) -> list[ProbeRequest]:
    """The requests of `probe`, all about one random number (no exam content). The first three use the
    Responses interface with the parts the toolkit's scorer sends (input_file with the PDF inline); the
    next two send the same PDFs through the chat interface. One PDF has the number as text, the other only
    as an image, like a scan. The last request asks for a plain reply but requires a JSON schema, so the
    reply is JSON only if the server enforces the schema. Returns (name, interface, content, response_format)."""
    say = f"Reply with the number {number} and nothing else."
    ask = "Which number is written in this PDF? Reply with the digits only."
    pdfs = [("PDF with text", images.data_url(images.number_pdf(number), "application/pdf")),
            ("PDF with the number as an image", images.data_url(images.number_pdf(number, True), "application/pdf"))]
    requests: list[ProbeRequest] = [
        ("Responses interface, text only", "responses", [{"type": "input_text", "text": say}], None)]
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


def probe_verdict(reply: str, number: int, schema: bool) -> str:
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


def cmd_probe(args: argparse.Namespace) -> None:
    """Check whether the server accepts what the toolkit's scorer sends, with generated requests (no exam content)."""
    llm = LLM(args.env, args.fake)
    available = llm.list_models()
    models = args.models or [m for m in available if m.startswith(CSCS_PREFIX)] or available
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


def cmd_view(args: argparse.Namespace) -> None:
    """Write an HTML page with one model's answers next to the questions, official solutions and rubrics, with
    the formulas rendered by MathJax in the browser, for checking answers by hand. The page stays in the
    workspace; the browser only downloads the MathJax script. The graders' points are left out unless --grades
    is given, so that the answers can be checked blind first."""
    workspace = open_workspace(args.workspace, args.fake)
    require_file(workspace / "items.json", "Run check first.")
    items: list[exam_items.Item] = read_json(workspace / "items.json")["items"]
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
        answer: exam_items.AnswerFile = read_json(path)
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
                grade: exam_items.GradeFile = read_json(grade_path)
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


BENCH_CAVEAT = ("Comparison of decomposers: how well models outline and decompose the exams, not how well they answer "
                "them.\nNote: the reference outlines and the reviewed AML items were made by correcting Kimi K2.7 Code's "
                "own output, so text similarity, and to a lesser extent the outline measures, favour that model. Points "
                "and pages come from the exam and do not.")


def prepare_bench_exam(bench: Path, source: Path, needs_pages: bool) -> str:
    """Copy what outline and decompose need from an exam's workspace into bench/<exam>/, after checking that its
    outline.txt passes check_outline, since it is the reference for every model. The exam's reviewed items.txt,
    if any, becomes reference.txt. Returns the exam's name; exits before any request if something is missing."""
    name = source.name
    for required in ("extracted.txt", "outline.txt"):
        if not (source / required).exists():
            sys.exit(f"{name}: no {required} in its workspace. Run extract and outline there first.")
    outline, problems = exam_items.parse_outline_text((source / "outline.txt").read_text(encoding="utf-8"))
    problems += exam_items.check_outline(outline, page_count(source))
    if problems:
        sys.exit(f"{name}: outline.txt has {len(problems)} problem(s), the first: {problems[0]}. It is the reference "
                 "for every model, so correct it first.")
    if needs_pages:
        needed = {n for part in outline["exercises"] for n in range(part["first_page"], part["last_page"] + 1)}
        absent = sorted(n for n in needed if not (source / "pages" / f"page_{n:02d}.png").exists())
        if absent:
            sys.exit(f"{name}: no page images for pages {absent}, which the models that read page images need. "
                     "Run extract --images there first.")
    target = bench / name
    target.mkdir(parents=True, exist_ok=True)
    for file in ("extracted.txt", "source.json", "outline.txt"):
        if (source / file).exists():
            shutil.copyfile(source / file, target / file)
    if (source / "items.txt").exists():
        shutil.copyfile(source / "items.txt", target / "reference.txt")
    else:
        (target / "reference.txt").unlink(missing_ok=True)
    # A link to the exam's page images rather than a copy. It is made again if the workspace has moved since.
    link, pages = target / "pages", source / "pages"
    if link.is_symlink() and link.readlink() != pages:
        link.unlink()
    if pages.is_dir() and not link.is_symlink():
        link.symlink_to(pages, target_is_directory=True)
    return name


def run_bench_model(args: argparse.Namespace, bench: Path, exams: list[str], model: str, modes: list[bool],
                    stop: threading.Event) -> str:
    """One model's share of the benchmark, run in its own thread, so that the models work in parallel while each
    model's requests go one after another: its outline of each exam, then decompose in each of its modes (True for
    page images), and all of that again (--passes) for what is still missing, since replies that were cut off
    often arrive whole later. Each step is a run of pipeline.py whose output goes to logs/<model>.log, and finished
    work is never requested again. Returns a one-line summary."""
    log = bench / "logs" / f"{slug(model)}.log"
    log.parent.mkdir(exist_ok=True)
    # -u: write each line to the log at once, so that `tail -f` shows progress during a long step.
    base = [sys.executable, "-u", str(PIPELINE), "--env", args.env] + (["--fake"] if args.fake else [])
    incomplete = 0
    with log.open("a", encoding="utf-8") as out:
        def step(title: str, command: list[str]) -> bool:
            out.write(f"\n===== {now()} {title} =====\n")
            out.flush()
            code = subprocess.run(base + command, stdout=out, stderr=subprocess.STDOUT).returncode
            if code == -signal.SIGINT:  # Ctrl+C reached the step as well: start nothing new
                stop.set()
            return code == 0

        for run in range(1, args.passes + 1):
            incomplete = 0
            for exam in exams:
                own = bench / exam / "outlines" / slug(model)
                if not stop.is_set() and not (own / "outline.txt").exists():
                    own.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(bench / exam / "extracted.txt", own / "extracted.txt")
                    command = ["outline", str(own), "--model", model, "--attempts", str(args.attempts)]
                    if not step(f"pass {run}: outline of {exam}", command + ["--no-schema"] * args.no_schema):
                        incomplete += 1
                for images_mode in modes:
                    if stop.is_set():
                        return f"{model}: stopped -> logs/{log.name}"
                    command = ["decompose", str(bench / exam), "--model", model, "--parts-only",
                               "--attempts", str(args.attempts), "--max-tokens", str(args.max_tokens)]
                    mode = "page images" if images_mode else "text"
                    if not step(f"pass {run}: decompose {exam} from {mode}", command + ["--images"] * images_mode):
                        incomplete += 1
            if not incomplete:
                break
    state = "complete" if not incomplete else f"{incomplete} step(s) still incomplete after {args.passes} pass(es)"
    return f"{model}: {state} -> logs/{log.name}"


def cmd_decomposer_bench(args: argparse.Namespace) -> None:
    """Compare models as decomposer, on outline and decompose: copy the exams into one folder, run each model in its
    own thread (outline from the text; decompose from page images for --models, from the text for --text-models,
    always with the exam's own checked outline), then score them with decomposer-report. Running it again continues
    where it stopped."""
    bench = open_workspace(args.bench, args.fake)
    modes: dict[str, list[bool]] = {}
    for model in args.models:
        modes.setdefault(model, []).append(True)
    for model in args.text_models:
        modes.setdefault(model, []).append(False)
    for model in args.outline_models:  # outline only, for models too slow to decompose a whole exam overnight
        modes.setdefault(model, [])
    if not modes:
        sys.exit("Give the models to compare with --models (page images), --text-models (extracted text) and/or "
                 "--outline-models (outline only).")
    others = [model for model in modes if not model.startswith(CSCS_PREFIX)]
    if others and not args.fake:
        sys.exit(f"outline and decompose send the official solutions, which only models run by CSCS may receive: "
                 f"{', '.join(others)} refused")
    sources = [Path(path).expanduser().resolve() for path in args.exams]
    names = [source.name for source in sources]
    clashes = sorted({name for name in names if names.count(name) > 1 or name in ("logs", "results")})
    if clashes:
        sys.exit(f"Each exam gets a folder named after its workspace, so the names must differ and not be logs or "
                 f"results: {', '.join(clashes)}. Rename the workspaces.")
    if not args.fake:  # a misspelt name would otherwise only show up in the morning, as failed steps
        available = set(LLM(args.env, args.fake).list_models())
        unknown = [model for model in modes if model not in available]
        if unknown:
            sys.exit(f"Not on the server: {', '.join(unknown)}. The models command lists the names.")
    exams = [prepare_bench_exam(bench, source, bool(args.models)) for source in sources]
    # Which models each exam was given to, so that decomposer-report counts what a model never finished as missing.
    plan = read_bench_plan(bench)
    for exam in exams:
        planned = plan.setdefault(exam, {})
        for model, model_modes in modes.items():
            planned[model] = sorted(set(planned.get(model, [])) | {"images" if m else "text" for m in model_modes})
    write_json(bench / "bench.json", plan)
    print(f"{len(modes)} model(s) on {len(exams)} exam(s) in parallel; each model's progress is in "
          f"{bench / 'logs'}/", flush=True)
    stop = threading.Event()
    interrupted = False
    with ThreadPoolExecutor(max_workers=len(modes)) as pool:
        futures = {pool.submit(run_bench_model, args, bench, exams, model, model_modes, stop): model
                   for model, model_modes in modes.items()}
        try:
            for future in as_completed(futures):
                try:
                    print(future.result(), flush=True)
                except Exception as error:  # one model's failure must not hide the others or the report
                    print(f"{futures[future]}: stopped by an error ({type(error).__name__})", flush=True)
        except KeyboardInterrupt:
            interrupted = True
            stop.set()
            print("Stopping: the running steps were interrupted, and nothing new is started ...", flush=True)
    if interrupted:
        sys.exit("Stopped. Run the same command again to continue where it stopped.")
    report_bench(bench)


def read_bench_plan(bench: Path) -> dict[str, dict[str, list[str]]]:
    """bench.json as {exam: {model: modes}}: the models each exam was given to, and in which modes ("images",
    "text"; none for outline only). A file of the first version, which paired every model with every exam, is
    converted."""
    plan = read_json(bench / "bench.json") if (bench / "bench.json").exists() else {}
    if "models" in plan and "exams" in plan:  # the first version: {"exams": [...], "models": {model: modes}}
        plan = {exam: dict(plan["models"]) for exam in plan["exams"]}
    return plan


def bench_folders(path: Path) -> list[Path]:
    return sorted(p for p in path.iterdir() if p.is_dir()) if path.is_dir() else []


def bench_model_name(folder_name: str) -> str:
    """The model's name for the report, from an outlines/ or draft_parts/ folder: without the -images suffix and
    without the CSCS-Inference_ prefix that every model in a bench has."""
    return folder_name.removesuffix("-images").removeprefix("CSCS-Inference_")


def same_points(a: object, b: object) -> bool:
    """True for two equal numbers, or two missing values (points that neither outline states)."""
    if a is None or b is None:
        return a is None and b is None
    return exam_items.is_number(a) and exam_items.is_number(b) and abs(a - b) < 1e-9


def share(count: float, total: int) -> float | str:
    return round(count / total, 3) if total else ""


def bench_outline_rows(exam_dir: Path, models: list[str]) -> list[dict]:
    """One row per model that outlined this exam or was asked to (`models`; one that never wrote an outline counts
    as missing), compared with the exam's own outline.txt, the reference."""
    reference, _ = exam_items.parse_outline_text((exam_dir / "outline.txt").read_text(encoding="utf-8"))
    ref = {part["label"]: part for part in reference["exercises"]}
    rows = []
    folders = set(bench_folders(exam_dir / "outlines")) | {exam_dir / "outlines" / slug(model) for model in models}
    for folder in sorted(folders, key=lambda path: path.name):
        record = read_json(folder / "outline.json") if (folder / "outline.json").exists() else {}
        row: dict = {"exam": exam_dir.name, "model": bench_model_name(folder.name), "written": "no",
                     "exercises": "", "usable": "", "labels_found": "", "extra_labels": "", "pages_exact": "",
                     "pages_covering": "", "points_equal": "", "total_equal": "", "problems": "",
                     "requests": record.get("requests", ""), "tokens": record.get("completion_tokens", ""),
                     "seconds": record.get("seconds", "")}
        if (folder / "outline.txt").exists():
            outline, problems = exam_items.parse_outline_text((folder / "outline.txt").read_text(encoding="utf-8"))
            problems += exam_items.check_outline(outline, page_count(exam_dir))
            own = {part["label"]: part for part in outline["exercises"]}
            found = [label for label in ref if label in own]
            exact = [label for label in found if (own[label]["first_page"], own[label]["last_page"])
                     == (ref[label]["first_page"], ref[label]["last_page"])]
            # A range that is wider than the reference costs a few tokens; a narrower one loses part of the exercise.
            covering = [label for label in found if own[label]["first_page"] <= ref[label]["first_page"]
                        and own[label]["last_page"] >= ref[label]["last_page"]]
            points = [label for label in found if same_points(own[label]["points"], ref[label]["points"])]
            row.update(written="yes", exercises=len(own), usable=share(len(set(covering) & set(points)), len(ref)),
                       labels_found=share(len(found), len(ref)), extra_labels=len(set(own) - set(ref)),
                       pages_exact=share(len(exact), len(ref)), pages_covering=share(len(covering), len(ref)),
                       points_equal=share(len(points), len(ref)),
                       total_equal="yes" if same_points(outline["total_points"], reference["total_points"]) else "no",
                       problems=len(problems))
        rows.append(row)
    return rows


def draft_problems(text: str) -> tuple[list[exam_items.Item], int]:
    """The items of one exercise draft and the number of format problems in them, leaving out the review flags and
    the exam's total, which a single exercise cannot be judged by."""
    data, problems = exam_items.parse_items_text(text)
    data["total_points"] = None
    problems += [p for p in exam_items.check_items(data)
                 if "needs_review" not in p and "total_points" not in p and "no items found" not in p]
    return data["items"], len(problems)


def reference_by_exercise(text: str, labels: list[str]) -> tuple[dict[str, list[exam_items.Item]], int]:
    """The reviewed items of each exercise, and the number of items that belong to none. Each item goes to the
    longest label its ID starts with, so that exercise I does not take the items of II and III; exercises without
    reviewed items are left out, so that they do not count against any model."""
    data, _ = exam_items.parse_items_text(text)
    by_label: dict[str, list[exam_items.Item]] = {label: [] for label in labels}
    unmatched = 0
    for item in data["items"]:
        matches = [label for label in labels if re.match(rf"{re.escape(label)}(?![0-9])", item["id"])]
        if matches:
            by_label[max(matches, key=len)].append(item)
        else:
            unmatched += 1
    return {label: items for label, items in by_label.items() if items}, unmatched


def text_similarity(a: exam_items.Item, b: exam_items.Item) -> float:
    """Mean similarity (0 to 1) of the question with its context, the solution and the rubric of two items,
    compared word by word, which stays fast for long solutions."""
    def words(item: exam_items.Item) -> list[list[str]]:
        return [(item["context"] + " " + item["question"]).split(), item["solution"].split(),
                " ".join(step["description"] for step in item["rubric"]).split()]
    ratios = [difflib.SequenceMatcher(None, x, y, autojunk=False).ratio() for x, y in zip(words(a), words(b))]
    return sum(ratios) / len(ratios)


def bench_decompose_rows(exam_dir: Path, planned: list[str]) -> tuple[list[dict], list[dict], int]:
    """(one row per model and mode, one row per model, mode and exercise, the number of reviewed items that belong
    to no exercise) for this exam. `planned` names the draft_parts folders of the models that were asked to
    decompose it, so that one that never started counts as missing. Each exercise is judged by the exam's own
    outline; where reference.txt exists, the items of each exercise are also compared with the reviewed ones,
    aligned by their order, so that a model is not counted wrong for naming 1.1 what was 1a."""
    reference, _ = exam_items.parse_outline_text((exam_dir / "outline.txt").read_text(encoding="utf-8"))
    parts: list[exam_items.Part] = reference["exercises"]
    ref_items: dict[str, list[exam_items.Item]] = {}
    unmatched = 0
    if (exam_dir / "reference.txt").exists():
        ref_items, unmatched = reference_by_exercise((exam_dir / "reference.txt").read_text(encoding="utf-8"),
                                                     [part["label"] for part in parts])
    folders = sorted(set(bench_folders(exam_dir / "draft_parts")) | {exam_dir / "draft_parts" / name for name in planned},
                     key=lambda path: path.name)
    drafts: dict[Path, dict[str, tuple[list[exam_items.Item], int] | None]] = {}
    for folder in folders:
        drafts[folder] = {}
        for part in parts:
            path = folder / f"exercise_{slug(part['label'])}.txt"
            drafts[folder][part["label"]] = draft_problems(path.read_text(encoding="utf-8")) if path.exists() else None

    def signature(items: list[exam_items.Item]) -> tuple:
        return tuple(item["max_points"] for item in items)

    summary, exercise_rows = [], []
    for folder in folders:
        mode = "images" if folder.name.endswith("-images") else "text"
        model = bench_model_name(folder.name)
        usable = drafted = structure = rubric = ids = aligned = cut_off = 0
        agreements, similarities = [], []
        tokens = reasoning = seconds = extra = 0
        for part in parts:
            label, found = part["label"], drafts[folder][part["label"]]
            meta_path = folder / f"exercise_{slug(label)}.json"
            meta = read_json(meta_path) if meta_path.exists() else {}
            tokens += meta.get("completion_tokens") or 0
            reasoning += meta.get("reasoning_chars") or 0
            seconds += meta.get("seconds") or 0
            extra += max((meta.get("requests") or 1) - 1, 0)
            row = {"exam": exam_dir.name, "model": model, "mode": mode, "exercise": label,
                   "status": "missing", "items": "", "points": "", "expected_points": part["points"] or "",
                   "cut_off": "", "agreement": "", "same_structure_as_reference": "",
                   "requests": meta.get("requests", ""), "tokens": meta.get("completion_tokens", ""),
                   "seconds": meta.get("seconds", "")}
            if found is not None:
                items, problems = found
                drafted += 1
                points = sum(item["max_points"] for item in items if exam_items.is_number(item["max_points"]))
                expected = part["points"]
                points_ok = expected is None or abs(points - expected) < 1e-9
                # A reply cut off at the token limit is kept, but its last item may be incomplete.
                cut = meta.get("finish_reason") == "length"
                cut_off += cut
                ok = points_ok and not problems and bool(items) and not cut
                usable += ok
                # Agreement with the other models; the same model's other mode is not another opinion.
                others = [d[0] for f in folders if bench_model_name(f.name) != model
                          for d in [drafts[f][label]] if d is not None]
                agreement = share(sum(signature(o) == signature(items) for o in others), len(others))
                if agreement != "":
                    agreements.append(agreement)
                status = ("ok" if ok else "points differ" if not points_ok else "format problems" if problems
                          else "cut off")
                row.update(status=status, items=len(items), points=points, cut_off="yes" if cut else "",
                           agreement=agreement)
                if label in ref_items:
                    same = signature(items) == signature(ref_items[label])
                    structure += same
                    row["same_structure_as_reference"] = "yes" if same else "no"
                    if same:
                        for mine, theirs in zip(items, ref_items[label]):
                            aligned += 1
                            rubric += [s["points"] for s in mine["rubric"]] == [s["points"] for s in theirs["rubric"]]
                            ids += mine["id"] == theirs["id"]
                            similarities.append(text_similarity(mine, theirs))
            exercise_rows.append(row)
        summary.append({
            "exam": exam_dir.name, "model": model, "mode": mode, "exercises": len(parts),
            "drafted": drafted, "usable": usable, "cut_off": cut_off,
            "agreement": round(sum(agreements) / len(agreements), 3) if agreements else "",
            "structure_vs_reference": share(structure, len(ref_items)) if ref_items else "",
            "rubric_vs_reference": share(rubric, aligned) if ref_items else "",
            "ids_vs_reference": share(ids, aligned) if ref_items else "",
            "text_vs_reference": round(sum(similarities) / len(similarities), 3) if similarities else "",
            "tokens": tokens, "reasoning_chars": reasoning, "minutes": round(seconds / 60, 1),
            "extra_requests": extra,
        })
    return summary, exercise_rows, unmatched


def print_table(rows: list[dict], columns: list[tuple[str, str]], indent: str = "  ") -> None:
    """Print rows as a table of the given (key, heading) columns; numbers below 1 with two decimals."""
    def cell(value: object) -> str:
        if value == "" or value is None:
            return "-"
        if isinstance(value, float):
            return f"{value:.2f}" if value <= 1 else f"{value:g}"
        return str(value)
    table = [[heading for _, heading in columns]] + [[cell(row[key]) for key, _ in columns] for row in rows]
    widths = [max(len(line[i]) for line in table) for i in range(len(columns))]
    for line in table:
        print(indent + "  ".join(value.ljust(width) for value, width in zip(line, widths)).rstrip())


def report_bench(bench: Path) -> None:
    """Score every model in a bench folder, print one table per exam and a ranking, and write results/*.csv. The
    models and exams that bench.json records count in full, so that a model that stopped early does not look
    better than one that finished."""
    exams = [folder for folder in bench_folders(bench) if (folder / "outline.txt").exists()]
    if not exams:
        sys.exit("No exams in this folder. Run decomposer-bench first.")
    plan = read_bench_plan(bench)
    outlines, decomposes, exercises = [], [], []
    unmatched: dict[str, int] = {}
    for exam_dir in exams:
        planned = plan.get(exam_dir.name, {})
        outlines += bench_outline_rows(exam_dir, list(planned))
        folders = [slug(model) + ("-images" if mode == "images" else "") for model, modes in planned.items()
                   for mode in modes]
        summary, rows, unmatched[exam_dir.name] = bench_decompose_rows(exam_dir, folders)
        decomposes += summary
        exercises += rows
    results = bench / "results"
    results.mkdir(exist_ok=True)
    for name, rows in (("outline", outlines), ("decompose", decomposes), ("decompose_exercises", exercises)):
        if rows:
            write_csv(results / f"{name}.csv", rows)
        else:
            (results / f"{name}.csv").unlink(missing_ok=True)  # from an earlier report, it would look current
    charts = figures.write_bench_figures(results, decomposes, outlines)
    for name in ("decompose.svg", "decompose_cost.svg", "outline.svg"):
        if results / name not in charts:
            (results / name).unlink(missing_ok=True)
    print(BENCH_CAVEAT)

    print("\nOutline, against each exam's own outline.txt (share of its exercises):")
    for exam_dir in exams:
        print(f" {exam_dir.name}")
        print_table([r for r in outlines if r["exam"] == exam_dir.name],
                    [("model", "model"), ("usable", "usable"), ("labels_found", "found"), ("pages_exact", "exact"),
                     ("pages_covering", "covering"), ("points_equal", "points"), ("total_equal", "total"),
                     ("problems", "problems"), ("tokens", "tokens"), ("seconds", "s")])
    print("\nDecompose, per exam (usable: drafted, points as in the outline, no format problems):")
    for exam_dir in exams:
        rows = [r for r in decomposes if r["exam"] == exam_dir.name]
        reference = ""
        if (exam_dir / "reference.txt").exists():
            reference = " (with the reviewed items as reference" + (
                f"; {unmatched[exam_dir.name]} of them belong to no exercise of the outline)"
                if unmatched[exam_dir.name] else ")")
        print(f" {exam_dir.name}{reference}")
        columns = [("model", "model"), ("mode", "mode"), ("drafted", "drafted"), ("usable", "usable"),
                   ("cut_off", "cut off"), ("agreement", "agree")]
        if reference:
            columns += [("structure_vs_reference", "structure"), ("rubric_vs_reference", "rubric"),
                        ("ids_vs_reference", "ids"), ("text_vs_reference", "text")]
        print_table(rows, columns + [("tokens", "tokens"), ("minutes", "min"), ("extra_requests", "retries")])

    ranking: dict[tuple[str, str], dict] = {}
    for row in decomposes:
        entry = ranking.setdefault((row["model"], row["mode"]), {"model": row["model"], "mode": row["mode"],
                                                                 "exercises": 0, "drafted": 0, "usable": 0,
                                                                 "tokens": 0, "minutes": 0.0})
        for key in ("exercises", "drafted", "usable", "tokens", "minutes"):
            entry[key] += row[key]
    for entry in ranking.values():
        entry["usable_share"] = share(entry["usable"], entry["exercises"])
        entry["minutes"] = round(entry["minutes"], 1)
    print("\nDecompose, all exams, ranked by usable exercises:")
    print_table(sorted(ranking.values(), key=lambda e: (-(e["usable_share"] or 0), e["tokens"])),
                [("model", "model"), ("mode", "mode"), ("usable_share", "usable"), ("usable", "of"),
                 ("exercises", "exercises"), ("drafted", "drafted"), ("tokens", "tokens"), ("minutes", "min")])

    outline_ranking: dict[str, dict] = {}
    for row in outlines:
        entry = outline_ranking.setdefault(row["model"], {"model": row["model"], "exams": 0, "written": 0,
                                                         "usable_sum": 0.0, "tokens": 0})
        entry["exams"] += 1
        entry["written"] += row["written"] == "yes"
        entry["usable_sum"] += row["usable"] or 0
        entry["tokens"] += row["tokens"] or 0
    for entry in outline_ranking.values():
        entry["usable"] = round(entry["usable_sum"] / entry["exams"], 3)
    print("\nOutline, all exams, ranked by the mean share of usable lines (right exercise, pages covering, points):")
    print_table(sorted(outline_ranking.values(), key=lambda e: (-e["usable"], e["tokens"])),
                [("model", "model"), ("usable", "usable"), ("written", "written"), ("exams", "of exams"),
                 ("tokens", "tokens")])
    print(f"\n-> {results}/outline.csv, decompose.csv and decompose_exercises.csv; charts: "
          f"{', '.join(chart.name for chart in charts)}")


def cmd_decomposer_report(args: argparse.Namespace) -> None:
    report_bench(open_workspace(args.bench, args.fake))


def add_parsers(sub: argparse._SubParsersAction) -> None:
    """Register the helper commands and their options on the subparsers of pipeline.main."""
    sub.add_parser("models", help="list the models on the endpoint").set_defaults(func=cmd_models)

    p = sub.add_parser("drafts", help="compare the exercise drafts of different models by structure (no exam text)")
    p.add_argument("workspace")
    p.set_defaults(func=cmd_drafts)

    p = sub.add_parser("vision", help="check which models can read images (sends a generated picture of a number)")
    p.add_argument("--models", type=model_list, help="comma-separated model names (default: all CSCS-Inference models)")
    p.add_argument("--detailed", action="store_true",
                   help="also try a system message, three images in one request and a page-sized image")
    p.set_defaults(func=cmd_vision)

    p = sub.add_parser("probe", help="check whether the server accepts what the toolkit's scorer sends: the Responses "
                                     "interface, PDF files and JSON schemas (generated requests, no exam content)")
    p.add_argument("--models", type=model_list, help="comma-separated model names (default: all CSCS-Inference models)")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("view", help="write an HTML page with one model's answers, the questions, solutions and "
                                    "rubrics, with rendered formulas, for checking answers by hand")
    p.add_argument("workspace")
    p.add_argument("--solver", required=True, help="the model whose answers to show")
    p.add_argument("--run", type=int, default=1)
    p.add_argument("--grades", action="store_true",
                   help="also show the graders' points and reasons (leave it out to check the answers blind)")
    p.set_defaults(func=cmd_view)

    p = sub.add_parser("decomposer-bench", help="compare models as decomposer, on outline and decompose (not on "
                                                "answering exams): copies of several exams in one folder, one thread "
                                                "per model, then decomposer-report (only CSCS-Inference models)")
    p.add_argument("bench", metavar="FOLDER", help="the folder for the comparison, in ~/dslab-private")
    p.add_argument("--exams", nargs="+", required=True, metavar="WORKSPACE",
                   help="exam workspaces, each with extracted.txt and a checked outline.txt, which is the reference; "
                        "an exam's reviewed items.txt, if any, is the reference for its items")
    p.add_argument("--models", type=model_list, default=[],
                   help="comma-separated models that decompose from page images (check them with vision --detailed)")
    p.add_argument("--text-models", type=model_list, default=[],
                   help="comma-separated models that decompose from the extracted text")
    p.add_argument("--outline-models", type=model_list, default=[],
                   help="comma-separated models that only outline the exams (one request per exam), for models too "
                        "slow to decompose them all")
    p.add_argument("--attempts", type=int, default=3, help="requests per outline and per exercise (default: %(default)s)")
    p.add_argument("--max-tokens", type=int, default=16000, help="token limit per exercise (default: %(default)s)")
    p.add_argument("--passes", type=int, default=2,
                   help="rounds over all exams; later rounds request only what is still missing (default: %(default)s)")
    p.add_argument("--no-schema", action="store_true",
                   help="let outline send no JSON schema (response_format), for models that do not accept one")
    p.set_defaults(func=cmd_decomposer_bench)

    p = sub.add_parser("decomposer-report", help="score and rank the models of a decomposer-bench folder (numbers "
                                                 "only) and write "
                                            "results/outline.csv, decompose.csv and decompose_exercises.csv")
    p.add_argument("bench", metavar="FOLDER")
    p.set_defaults(func=cmd_decomposer_report)
