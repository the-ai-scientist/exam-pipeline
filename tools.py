"""Helper commands of the pipeline, registered by add_parsers:

    models      list the models available on the server
    drafts      compare the exercise drafts of different models by their structure
    vision      check which models read images
    probe       check whether the server accepts the toolkit's requests (Responses interface, PDFs, JSON schemas)
    view        answers -> view/<model>-run<k>.html, with rendered formulas, for checking answers by hand

vision and probe send only generated pictures and PDFs of random numbers, never exam content. The comparison of
decomposers (decomposer-bench, decomposer-report) is in bench.py.
"""

import argparse
import json
import random
import re
import sys
from html import escape

import exam_items
import images
from common import items_of_exercise, model_list, open_workspace, read_json, require_file, slug, strip_thinking
from llm import CSCS_PREFIX, LLM, IncompleteReply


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
        total = exam_items.points_of(data["items"])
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
