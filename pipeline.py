#!/usr/bin/env python3
"""Pipeline for one exam: let models answer the questions and grade the answers with another model.

Each step is a command that works on an exam workspace in ~/dslab-private:

    check       items.txt -> items.json and questions.json
    solve       questions.json -> answers/<model>/run<k>/<item>.json
    grade       items.json + answers -> grades/<grader>/<model>/run<k>/<item>.json
    report      grades -> report_items.csv and report_summary.csv

The helper commands models, vision, probe and view are in tools.py, and the helpers shared by them in common.py.
Console output never contains exam text. The points printed by grade and report are results and stay private. The
commands are described in docs/steps.md.
"""

import argparse
import sys
import time
from typing import cast

import exam_items
import prompts
import tools
from common import (model_list, now, open_workspace, parse_json, read_json, require_file, slug, strip_thinking,
                    write_csv, write_json)
from llm import DEFAULT_ENV, LLM, Message, ReplyInfo

NO_SCHEMA_HELP = "do not send the JSON schema of the reply (response_format), for servers that do not support it"
TEMPERATURE_HELP = ("sampling temperature; by default none is sent, so the model's recommended settings apply "
                    "(greedy decoding at 0 can make reasoning models loop)")


def retry_messages(messages: list[Message], reply: str, problems: list[str]) -> list[Message]:
    """The conversation for another try: the model's own reply and what was wrong with it, so that the next reply can
    differ."""
    return messages + [
        {"role": "assistant", "content": reply},
        {"role": "user", "content": "Your reply had these problems: " + "; ".join(problems)
         + ". Reply again with corrected JSON only."},
    ]


def cmd_check(args: argparse.Namespace) -> None:
    workspace = open_workspace(args.workspace, args.fake)
    source = workspace / "items.txt"
    require_file(source, "Export the exam with problemdb/scripts/export_pipeline.py first.")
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
    parser = argparse.ArgumentParser(description="Let models answer an exam and grade their answers with another model.")
    parser.add_argument("--env", default=str(DEFAULT_ENV),
                        help="file with API_BASE_URL and SWISSAI_RESEARCH_API_KEY (default: %(default)s)")
    parser.add_argument("--fake", action="store_true",
                        help="use canned synthetic replies instead of real models, for testing")
    sub = parser.add_subparsers(dest="command", required=True)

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

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
