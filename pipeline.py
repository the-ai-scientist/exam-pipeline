#!/usr/bin/env python3
"""Let models answer exams of the question database (problemdb/) and grade their answers with another model.

Each step takes exam folders, subject folders or the whole data folder of the question database, and writes into a
results folder, by default results/ in this repository (ignored by git):

    solve       exams -> <exam_id>/answers/<model>/run<k>/<item>.json
    grade       exams + answers -> <exam_id>/grades/<grader>/<model>/run<k>/<item>.json
    report      exams + grades -> _reports/<name>/items.csv, answers.csv, summary.csv, by_type.csv, selection.json

exams.py reads the exams from the question database, tools.py holds the helper commands models, vision and view, and
common.py the helpers shared by them. Console output never contains exam text. The points printed by grade and
report are results and stay private. The commands are described in docs/pipeline.md.
"""

import argparse
import sys
from pathlib import Path
from typing import cast

import exam_items
import exams
import images
import prompts
import tools
from common import (DEFAULT_RESULTS, IMAGES_SUFFIX, model_folder, model_list, now, open_results, parse_json,
                    read_json, run_parallel, say, slug, strip_thinking, text_hash, write_csv, write_json)
from llm import DEFAULT_ENV, LLM, Message, RateLimit, ReplyInfo

NO_SCHEMA_HELP = "do not send the JSON schema of the reply (response_format), for servers that do not support it"
PARALLEL_HELP = "requests sent at the same time (default: %(default)s); each answer and grade is a file of its own"
RATE_HELP = ("start at most this many requests per minute, for a server that limits them (the Swiss AI server "
             "allows 15 per key); by default no limit")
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


def solve_one(llm: LLM, args: argparse.Namespace, model: str, run: int, item: exam_items.ExamItem,
              out: Path) -> bool:
    """Ask one model under test one question and save its answer. Returns False if the request failed, which a
    rerun retries."""
    label = f"{model} run{run} {item['exam_id']} {item['item_id']}"
    question = item["question"]  # everything the model under test may see
    sent = question["figures"] if args.images else []
    text = prompts.figures_note(len(sent)) + prompts.solve_user(item["item_id"], question)
    urls = [images.file_url(Path(item["exam_dir"]) / file) for file in sent]
    messages = [
        {"role": "system", "content": prompts.SOLVE_SYSTEM.format(course=question["course"])},
        {"role": "user", "content": prompts.with_figures(text, urls)},
    ]
    try:
        reply, info = llm.chat(model, messages, "solve", {"item_id": item["item_id"]},
                               temperature=args.temperature, max_tokens=args.max_tokens, time_limit=args.time_limit)
    except Exception as error:  # keep going; a rerun retries what is missing
        say(f"{label}: request failed ({type(error).__name__}: {error})")
        return False
    seconds = info["seconds"]  # without the time spent waiting for the rate limit
    answer = strip_thinking(reply)
    record: exam_items.AnswerFile = {
        "exam_id": item["exam_id"], "item_id": item["item_id"], "model": model, "run": run,
        "course": question["course"], "temperature": args.temperature, "max_tokens": args.max_tokens,
        "time_limit": args.time_limit, "prompt_version": prompts.PROMPT_VERSION, "images": args.images, "figures_sent": sent,
        "question_hash": item["question_hash"],
        "created": now(), "seconds": round(seconds, 1),
        "finish_reason": info["finish_reason"], "usage": info["usage"],
        "answer": answer, "raw_reply": reply,
    }
    write_json(out, record)
    cut = {"length": ", cut off at max_tokens", "time": ", cut off at the time limit"}.get(info["finish_reason"], "")
    say(f"{label}: {len(answer)} characters in {seconds:.0f}s{cut}")
    return True


def cmd_solve(args: argparse.Namespace) -> None:
    results = open_results(args.results)
    items = exams.selected_items(args)
    unseen = sum(bool(item["question"]["figures"]) for item in items)
    if unseen and not args.images:
        print(f"{unseen} item(s) have figures that the models will not see; --images sends them")
    llm = LLM(args.env, args.fake, args.timeout)
    llm.require_models(args.models)
    llm.progress = args.parallel == 1  # one progress line per request would overwrite the others
    llm.rate = RateLimit(args.rate) if args.rate else None
    tasks, skipped = [], 0
    # Run by run, so that a command stopped early has every model's first run, and within a run part by part with the
    # models in turn, so that the parallel requests are shared among the models' servers: all of them on one model
    # slowed its answers down until many reached the server's limit of ten minutes per request.
    for run in range(1, args.runs + 1):
        for item in items:
            for model in args.models:
                folder = results / item["exam_id"] / "answers" / model_folder(model, args.images) / f"run{run}"
                out = folder / f"{slug(item['item_id'])}.json"
                if out.exists():
                    skipped += 1
                else:
                    tasks.append((model, run, item, out))
    answered = run_parallel(lambda task: solve_one(llm, args, *task), tasks, args.parallel)
    print(f"{answered.count(True)} answered, {skipped} already there, {answered.count(False)} failed")


def ask_grader(llm: LLM, args: argparse.Namespace, item: exam_items.ExamItem,
               answer: str) -> tuple[exam_items.Grade | None, list[str], int, ReplyInfo]:
    """Ask the grader until its reply passes check_grade. Unless --no-schema is given, the request carries
    GRADE_SCHEMA, so the server only lets the grader write JSON of the right shape; check_grade still checks
    the points. Returns (grade, problems, attempts, info), where info describes the last request."""
    rubric = item["grading"]["rubric"]
    question, solution = (item["question"]["figures"], item["grading"]["solution_figures"]) if args.images else ([], [])
    urls = [images.file_url(Path(item["exam_dir"]) / file) for file in question + solution]
    messages = [
        {"role": "system", "content": prompts.GRADE_SYSTEM},
        {"role": "user", "content": prompts.with_figures(prompts.figures_note(len(question), len(solution))
                                                          + prompts.grade_user(item, answer), urls)},
    ]
    meta = {"allowed": [criterion["allowed"] for criterion in rubric]}
    schema = None if args.no_schema else exam_items.GRADE_SCHEMA
    problems: list[str] = []
    info: ReplyInfo = {"usage": {}, "finish_reason": None, "reasoning_chars": 0, "seconds": 0}  # until one succeeds
    for attempt in range(1, args.attempts + 1):
        try:
            reply, info = llm.chat(args.model, messages, "grade", meta, temperature=args.temperature,
                                   max_tokens=args.max_tokens, response_format=schema)
        except Exception as error:
            problems = [f"request failed ({type(error).__name__}: {error})"]
            continue
        try:
            grade = parse_json(strip_thinking(reply))
            problems = exam_items.check_grade(grade, rubric)
        except ValueError as error:
            problems = [f"reply is not valid JSON ({error})"]
        except (KeyError, TypeError, AttributeError) as error:
            problems = [f"reply does not have the expected structure ({type(error).__name__})"]
        if not problems:  # check_grade accepted the reply, so it has the shape of Grade
            return cast(exam_items.Grade, grade), [], attempt, info
        messages = retry_messages(messages, reply, problems)
    return None, problems, args.attempts, info


def empty_grade(rubric: list[exam_items.Criterion]) -> exam_items.Grade:
    """The grade of an empty answer: 0 on every criterion, a score every criterion allows."""
    return {"steps": [{"index": n, "awarded": 0.0, "reason": "The answer is empty."} for n in range(1, len(rubric) + 1)],
            "total": 0.0, "flag_for_review": False, "comment": "Graded 0 without a request, since the answer is empty."}


def grade_one(llm: LLM, args: argparse.Namespace, item: exam_items.ExamItem, answer: exam_items.AnswerFile,
              out: Path) -> bool:
    """Grade one answer and save the grade. Returns False if no valid grade came back, which a rerun retries. An
    empty answer, cut off before the model wrote anything after its reasoning, gets 0 without a request."""
    label = f"{answer['model']} run{answer['run']} {item['exam_id']} {item['item_id']}"
    info: ReplyInfo = {"usage": {}, "finish_reason": None, "reasoning_chars": 0, "seconds": 0}
    if not answer["answer"].strip():
        grade, attempts = empty_grade(item["grading"]["rubric"]), 0
    else:
        if answer["model"] == args.model:
            say(f"{label}: warning, the grader is grading its own answer")
        found, problems, attempts, info = ask_grader(llm, args, item, answer["answer"])
        if found is None:
            say(f"{label}: no valid grade after {attempts} attempts: {'; '.join(problems)}")
            return False
        grade = found
    points = sum(step["awarded"] for step in grade["steps"])
    maximum = item["question"]["points"]
    record: exam_items.GradeFile = {
        "exam_id": item["exam_id"], "item_id": item["item_id"], "solver_model": answer["model"],
        "solver_images": answer["images"], "run": answer["run"], "grader_model": args.model,
        "grader_images": args.images, "grader_temperature": args.temperature,
        "schema": not args.no_schema, "prompt_version": prompts.PROMPT_VERSION,
        "grading_hash": item["grading_hash"], "answer_hash": text_hash(answer["answer"]),
        "criteria": [criterion["id"] for criterion in item["grading"]["rubric"]], "created": now(),
        "attempts": attempts, "seconds": info["seconds"], "usage": info["usage"],
        "reasoning_chars": info["reasoning_chars"], "points": points, "max_points": maximum,
        "flag_for_review": bool(grade.get("flag_for_review")), "grade": grade,
    }
    write_json(out, record)
    flag = ", flagged for review" if grade.get("flag_for_review") else ""
    how = "without a request, the answer is empty" if attempts == 0 else f"in {info['seconds']:.0f}s"
    say(f"{label}: {points:g}/{maximum:g} points {how}{flag}")
    return True


def cmd_grade(args: argparse.Namespace) -> None:
    results = open_results(args.results)
    items = exams.selected_items(args)
    llm = LLM(args.env, args.fake, args.timeout)
    llm.require_grader(args.model)
    llm.require_models([args.model])
    llm.progress = args.parallel == 1
    llm.rate = RateLimit(args.rate) if args.rate else None
    tasks, skipped, stale, blind = [], 0, 0, 0
    solvers = {slug(model) for model in args.solvers or []}
    for item in items:
        if item["grading"]["solution_figures"] and not args.images:
            blind += 1  # graded without the solution's figures, the grade would be a guess
            continue
        answers = results / item["exam_id"] / "answers"
        for path in sorted(answers.glob(f"*/run{args.run or '*'}/{slug(item['item_id'])}.json")):
            # By the answer's folder, which solve names after the model, before existing grades are counted, so that
            # other models' grades are not counted and their answers not even read.
            if solvers and path.relative_to(answers).parts[0].removesuffix(IMAGES_SUFFIX) not in solvers:
                continue
            # Filed by grader first, so that a second grader's grades of the same answers can sit next to them.
            grader = model_folder(args.model, args.images)
            out = results / item["exam_id"] / "grades" / grader / path.relative_to(answers)
            if out.exists():
                skipped += 1
                continue
            answer: exam_items.AnswerFile = read_json(path)
            if answer["question_hash"] != item["question_hash"]:
                stale += 1
                print(f"{answer['model']} run{answer['run']} {item['exam_id']} {item['item_id']}: the question has "
                      "changed since it was answered; delete the answer to ask again")
                continue
            tasks.append((item, answer, out))
    graded = run_parallel(lambda task: grade_one(llm, args, *task), tasks, args.parallel)
    print(f"{graded.count(True)} graded, {skipped} already there, {stale} answers to changed questions, "
          f"{graded.count(False)} failed")
    if blind:
        print(f"{blind} item(s) need the solution's figures and were left out; grade them with --images and a model "
              "that reads images")


SOLVER_KEYS = ("solver_model", "solver_images", "run")


def summarize(rows: list[dict], items: list[exam_items.ExamItem], keys: tuple[str, ...],
              answers: list[dict]) -> list[dict]:
    """One row per group of grades with the same values of keys: how many of the items have an answer and a valid
    grade, their points, and the share of points only when every item has one. Stale grades count as missing. An
    empty answer is one cut off at the token limit before the model wrote anything after its reasoning; it is graded
    0, and empty_points says how many points such answers were worth."""
    total = sum(item["question"]["points"] for item in items)
    ids = {(item["exam_id"], item["item_id"]) for item in items}
    summary = []
    for key in sorted({tuple(row[k] for k in keys) for row in rows}):
        group = [row for row in rows if tuple(row[k] for k in keys) == key]
        valid = [row for row in group if not row["stale"]]
        solver = dict(zip(keys, key))
        answered = sum((a["exam_id"], a["item_id"]) in ids and all(a[k] == solver[k] for k in SOLVER_KEYS)
                       for a in answers)
        empty = [row for row in valid if row["answer_chars"] == 0]
        points = sum(row["points"] for row in valid)
        summary.append({
            **solver, "answers": f"{answered}/{len(items)}", "items_graded": f"{len(valid)}/{len(items)}",
            "points": points, "max_points": total,
            "percent": round(100 * points / total, 1) if len(valid) == len(items) else "",
            "empty_answers": len(empty), "empty_points": sum(row["max_points"] for row in empty),
            "stale": len(group) - len(valid), "flagged": sum(row["flag_for_review"] for row in valid),
        })
    return summary


def cmd_report(args: argparse.Namespace) -> None:
    """Sum the points per grader, model and run over the selected items, and per answer type. A grade whose answer
    or whose question, solution or rubric has changed since is stale: it is listed but not counted. The share of
    points is given only when every selected item has a valid grade, since a share of an incomplete grading would
    look like a low score."""
    results = open_results(args.results)
    items = exams.selected_items(args)
    rows, answers = [], []
    for item in items:
        exam = results / item["exam_id"]
        for path in sorted((exam / "answers").glob(f"*/run*/{slug(item['item_id'])}.json")):
            answer = read_json(path)
            if answer["question_hash"] == item["question_hash"]:  # an answer to today's question
                answers.append({"solver_model": answer["model"], "solver_images": answer["images"],
                                "run": answer["run"], "exam_id": item["exam_id"], "item_id": item["item_id"]})
        for path in sorted((exam / "grades").glob(f"*/*/run*/{slug(item['item_id'])}.json")):
            grade: exam_items.GradeFile = read_json(path)
            # grades/<grader>/<solver>/run<k>/<item>.json grades answers/<solver>/run<k>/<item>.json
            answer_path = exam / "answers" / Path(*path.relative_to(exam / "grades").parts[1:])
            answer: exam_items.AnswerFile | None = read_json(answer_path) if answer_path.exists() else None
            if (answer is None or answer["question_hash"] != item["question_hash"]
                    or grade["answer_hash"] != text_hash(answer["answer"])):
                stale = "answer"
            elif grade["grading_hash"] != item["grading_hash"]:
                stale = "grade"
            else:
                stale = ""
            rows.append({
                "grader_model": grade["grader_model"], "grader_images": grade["grader_images"],
                "solver_model": grade["solver_model"], "solver_images": grade["solver_images"], "run": grade["run"],
                "exam_id": item["exam_id"], "item_id": item["item_id"], "problem": item["problem"],
                "answer_type": "+".join(item["answer_type"]),
                "figures": len(item["question"]["figures"]) + len(item["grading"]["solution_figures"]),
                "question_figures": len(item["question"]["figures"]),
                "solution_figures": len(item["grading"]["solution_figures"]),
                "points": grade["points"], "max_points": grade["max_points"],
                # what the grade cost: 0 attempts for an empty answer, graded without a request
                "grade_attempts": grade["attempts"], "grade_seconds": grade.get("seconds", ""),
                "grade_tokens": grade["usage"].get("completion_tokens", ""),
                "max_tokens": answer.get("max_tokens", "") if answer else "",  # the planted answers have none
                "finish_reason": answer["finish_reason"] if answer else "",
                "answer_chars": len(answer["answer"].strip()) if answer else "",
                "flag_for_review": grade["flag_for_review"], "stale": stale,
            })
    if not rows:
        sys.exit("No grades of these items yet. Run grade first.")
    folder = results / "_reports" / exams.report_name(items, exams.filters(args))
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder / "items.csv", rows)
    if answers:  # every answer to today's questions, graded or not: analysis.py tells a failed grade from no answer
        write_csv(folder / "answers.csv", answers)
    keys = ("grader_model", "grader_images", "solver_model", "solver_images", "run")
    whole = "no" if exams.filters(args) else "yes"  # whether the selection holds every reviewed item of its exams
    summary = [{**row, "whole_exam": whole} for row in summarize(rows, items, keys, answers)]
    write_csv(folder / "summary.csv", summary)
    by_type = []
    for answer_type in sorted({row["answer_type"] for row in rows}):
        typed = [item for item in items if "+".join(item["answer_type"]) == answer_type]
        by_type += [{"answer_type": answer_type, **row}
                    for row in summarize([row for row in rows if row["answer_type"] == answer_type], typed, keys,
                                         answers)]
    write_csv(folder / "by_type.csv", by_type)
    write_json(folder / "selection.json", {
        "created": now(), "paths": [str(path) for path in args.paths], "filters": exams.filters(args),
        "allow_draft": args.allow_draft, "dataset_commit": exams.dataset_commit(),
        "items": [f"{item['exam_id']}/{item['item_id']}" for item in items],
    })
    for row in summary:
        result = (f"{row['points']:g}/{row['max_points']:g} points ({row['percent']}%)" if row["percent"] != ""
                  else f"incomplete, {row['points']:g} points so far")
        solver = row["solver_model"] + (" with images" if row["solver_images"] else "")
        grader = row["grader_model"] + (" with images" if row["grader_images"] else "")
        stale = f", {row['stale']} stale" if row["stale"] else ""
        print(f"{solver} run{row['run']}, graded by {grader}: {result}, {row['items_graded']} items graded{stale}, "
              f"{row['flagged']} flagged")
    print(f"-> {folder}: items.csv, answers.csv, summary.csv, by_type.csv, selection.json")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Let models answer exams of the question database and grade their "
                                                 "answers with another model.")
    parser.add_argument("--env", default=str(DEFAULT_ENV),
                        help="file with API_BASE_URL and SWISSAI_RESEARCH_API_KEY (default: %(default)s)")
    parser.add_argument("--results", default=str(DEFAULT_RESULTS),
                        help="folder for the answers, grades and reports of every exam (default: %(default)s)")
    parser.add_argument("--timeout", type=float,
                        help="seconds of silence after which a request is given up and counts as failed (default: "
                             "API_TIMEOUT_SECONDS of the --env file, or 600)")
    parser.add_argument("--fake", action="store_true",
                        help="use canned synthetic replies instead of real models, for testing")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("solve", help="let the models under test answer the items of the exams")
    exams.add_selection_arguments(p)
    p.add_argument("--models", required=True, type=model_list, help="comma-separated model names")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--max-tokens", type=int, default=16000,
                   help="token limit per answer, including the model's reasoning (default: %(default)s)")
    p.add_argument("--time-limit", type=float,
                   help="seconds after which an answer is cut off and kept as written, as at --max-tokens; CSCS "
                        "ends a request after five or ten minutes, depending on the model, and keeps nothing "
                        "(default: no limit)")
    p.add_argument("--parallel", type=int, default=1, help=PARALLEL_HELP)
    p.add_argument("--rate", type=int, help=RATE_HELP)
    p.add_argument("--images", action="store_true",
                   help="send each question's figures (models that read images only, see the vision command)")
    p.set_defaults(func=cmd_solve)

    p = sub.add_parser("grade", help="grade every answer to the items of the exams with the grader model")
    exams.add_selection_arguments(p)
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
    p.add_argument("--run", type=int, help="grade only the answers of this run, such as 1 (default: every run)")
    p.add_argument("--parallel", type=int, default=1, help=PARALLEL_HELP)
    p.add_argument("--rate", type=int, help=RATE_HELP)
    p.add_argument("--images", action="store_true",
                   help="send the figures of the question and of the official solution, and grade the items that "
                        "need the latter (models that read images only)")
    p.set_defaults(func=cmd_grade)

    p = sub.add_parser("report", help="sum up the grades of the items of the exams per grader, model and run")
    exams.add_selection_arguments(p)
    p.set_defaults(func=cmd_report)

    tools.add_parsers(sub)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
