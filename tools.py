"""Helper commands of the pipeline, registered by add_parsers:

    models      list the models available on the server
    vision      check which models read images
    view        one exam's answers -> <exam_id>/view/<model>-run<k>.html, with rendered formulas, for checking
                answers by hand

vision sends only generated pictures of random numbers, never exam content.
"""

import argparse
import random
import re
import sys
from html import escape
from pathlib import Path

import exam_items
import exams
import images
from common import model_folder, model_list, open_results, read_json, slug, strip_thinking
from llm import LLM, IncompleteReply, is_cscs


def cmd_models(args: argparse.Namespace) -> None:
    for name in LLM(args.env, args.fake).list_models():
        print(name)


VISION_SYSTEM = "You are a careful assistant who reads text in images."
ASK_ONE = "Which number is written in this image? Reply with the digits only."
ASK_SEVERAL = "Each image shows one number. Reply with the numbers in the order of the images, separated by spaces."

# One request of `vision --detailed`: (name, system message or None, image URLs, question, numbers shown, images first)
VisionRequest = tuple[str, str | None, list[str], str, list[int], bool]


def vision_variants() -> list[VisionRequest]:
    """The requests of `vision --detailed`: the original check (question before the image), then the same
    with the image first, and three variants that each add one thing a real request may have: a system
    message, several images, or a page-sized image. Numbers are random, so they cannot be guessed."""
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
    except Exception as error:  # noqa: BLE001  any other error means the model cannot read images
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
    models = args.models or [m for m in available if is_cscs(m)] or available
    for model in models:
        if not args.detailed:
            number = random.randint(1000, 9999)
            verdict, _ = ask_vision(llm, model, None, [images.data_url(images.number_png(number))], ASK_ONE, [number])
            print(f"{model}: {verdict}")
            continue
        for name, system, urls, question, numbers, images_first in vision_variants():
            verdict, _ = ask_vision(llm, model, system, urls, question, numbers, images_first)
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
img {{ max-width: 100%; display: block; margin: 0.5rem 0; }}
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


def figure_tags(item: exam_items.ExamItem, files: list[str]) -> list[str]:
    """The figures as images inside the page, so that the page needs no files next to it."""
    return [f"<img src='{images.file_url(Path(item['exam_dir']) / file)}' alt='{escape(file)}'>" for file in files]


def cmd_view(args: argparse.Namespace) -> None:
    """Write an HTML page with one model's answers to one exam next to the questions, official solutions and
    rubrics, with the formulas rendered by MathJax in the browser, for checking answers by hand. The page stays in
    the results folder; the browser only downloads the MathJax script. The graders' points are left out unless
    --grades is given, so that the answers can be checked blind first."""
    results = open_results(args.results)
    items = exams.load_items([args.exam], args.allow_draft)
    exam_ids = sorted({item["exam_id"] for item in items})
    if len(exam_ids) != 1:
        sys.exit(f"{args.exam} holds {len(exam_ids)} exams; view shows one exam, so give the folder of one exam.")
    exam = results / exam_ids[0]
    solver = model_folder(args.solver, args.images)
    folder = exam / "answers" / solver / f"run{args.run}"
    graders = sorted(p for p in (exam / "grades").glob("*") if (p / solver).is_dir()) if args.grades else []
    title = f"Answers of {args.solver}{' with images' if args.images else ''} to {exam_ids[0]}, run {args.run}"
    intro = ("The solution, the rubric" + (" and the grades" if graders else "")
             + " of each item are folded; click to open them.")
    parts = [VIEW_HEAD.format(title=escape(title), intro=intro)]
    instructions = items[0]["question"]["instructions"]  # the same in every item of the exam
    if instructions:
        parts.append(f"<div class='text'><b>Exam instructions.</b> {escape(instructions)}</div>")
    shown = 0
    for item in items:
        path = folder / f"{slug(item['item_id'])}.json"
        if not path.exists():
            continue
        answer: exam_items.AnswerFile = read_json(path)
        question, grading = item["question"], item["grading"]
        shown += 1
        parts.append(f"<h2>Item {escape(item['item_id'])} ({question['points']:g} points)</h2>")
        if question["context"]:
            parts.append(f"<div class='text'>{escape(question['context'])}</div>")
        parts.append(f"<p class='text'><b>Question.</b> {escape(question['prompt'])}</p>")
        parts += figure_tags(item, question["figures"])
        cut = " <span class='note'>(cut off at the token limit)</span>" if answer.get("finish_reason") == "length" else ""
        parts.append(f"<p><b>Answer</b>{cut}</p><div class='answer'>{escape(answer['answer'])}</div>")
        solution_figures = "".join(figure_tags(item, grading["solution_figures"]))
        parts.append(f"<details><summary>Official solution</summary><div class='text'>{escape(grading['solution'])}"
                     f"</div>{solution_figures}</details>")
        steps = "".join(f"<li>{c['points']:g} | {escape(c['criterion'])} <span class='note'>(allowed scores "
                        f"{exam_items.scores_text(c['allowed'])})</span></li>" for c in grading["rubric"])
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
    out = exam / "view" / f"{solver}-run{args.run}{'-grades' if graders else ''}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(parts) + "\n</body></html>\n", encoding="utf-8")
    print(f"{shown} answers -> {out}")


def add_parsers(sub: argparse._SubParsersAction) -> None:
    """Register the helper commands and their options on the subparsers of pipeline.main."""
    sub.add_parser("models", help="list the models on the endpoint").set_defaults(func=cmd_models)

    p = sub.add_parser("vision", help="check which models can read images (sends a generated picture of a number)")
    p.add_argument("--models", type=model_list, help="comma-separated model names (default: all CSCS-Inference models)")
    p.add_argument("--detailed", action="store_true",
                   help="also try a system message, three images in one request and a page-sized image")
    p.set_defaults(func=cmd_vision)

    p = sub.add_parser("view", help="write an HTML page with one model's answers, the questions, solutions and "
                                    "rubrics, with rendered formulas, for checking answers by hand")
    p.add_argument("exam", type=Path, help="the folder of one exam in the question database")
    p.add_argument("--solver", required=True, help="the model whose answers to show")
    p.add_argument("--run", type=int, default=1)
    p.add_argument("--grades", action="store_true",
                   help="also show the graders' points and reasons (leave it out to check the answers blind)")
    p.add_argument("--images", action="store_true", help="show the answers of the run with figures (solve --images)")
    p.add_argument("--allow-draft", action="store_true", help="include problems that are still drafts")
    p.set_defaults(func=cmd_view)
