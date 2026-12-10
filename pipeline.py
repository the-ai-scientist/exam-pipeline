"""Let models answer exams of the question database (problemdb/) and grade their answers with another model.

Each step takes exam folders, subject folders or the whole data folder of the question database, and writes into a
results folder, by default results/ in this repository (ignored by git):

    solve       exams -> <exam_id>/answers/<model>/run<k>/<item>.json
    grade       exams + answers -> <exam_id>/grades/<grader>/<model>/run<k>/<item>.json
    report      exams + grades -> _reports/<name>/items.csv, answers.csv, summary.csv, by_type.csv, selection.json

exams.py reads the exams from the question database, tools.py holds the helper commands models, vision and view, and
common.py the helpers shared by them, and harnesses/ how a model answers (solve --harness and its modifiers). Console
output never contains exam text. The points printed by grade and report are results and stay private. The commands
are described in docs/reference/commands.md, the harnesses in docs/harnesses.md.
"""

import argparse
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import cast

import exam_items
import exams
import harnesses
import images
import prompts
import tools
from common import (ANSWER_FIGURES, BARE_HARNESS, DEFAULT_RESULTS, HARNESS_SEPARATOR, IMAGES_SUFFIX, answer_hash,
                    model_folder, model_list, now, open_results, parse_json, read_json, run_parallel, say, slug,
                    strip_thinking, write_csv, write_json)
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


def partial_path(out: Path) -> Path:
    """Where the requests already made for an answer wait until it is saved: <item>.partial.json next to <item>.json,
    a name that grade and report do not read."""
    return out.with_name(out.stem + ".partial.json")


def chosen_harness(args: argparse.Namespace, sandbox: str | None) -> harnesses.Harness:
    """The harness that the options of solve or report name: --harness, the sandbox backend given, --continuations
    with --continue-mode, --rag, and the modifiers."""
    if args.continuations < 0:
        sys.exit("--continuations must be 0 (no continuation) or more")
    continuation = harnesses.Continuation(args.continuations, args.continue_mode) if args.continuations else None
    rag = harnesses.Rag.load(args.rag) if args.rag else None
    image = getattr(args, "sandbox_image", harnesses.DEFAULT_IMAGE)  # only solve has the option
    return harnesses.harness(args.harness, args.modifiers, sandbox, image, continuation, rag)


def proposal_trace(args: argparse.Namespace, harness: harnesses.Harness, model: str, run: int,
                   item: exam_items.ExamItem, settings: dict) -> tuple[list[harnesses.Request] | None, str]:
    """For solve --proposals: the requests of the bare answer that becomes this answer's proposal, renamed as the
    correct strategy's proposer's, so that Session.chat replays them instead of asking the proposer again, and the
    answer's path; or None and why there is none. The bare answer must be the same model's, run's and part's, given
    with the same continuation, excerpts, modifiers and settings: only then are its requests the ones the proposer
    would send, since both agents get the same messages (harnesses/agent.py question_messages)."""
    bare = harnesses.Harness(harnesses.Bare(), harness.modifiers, None, harness.image, harness.continuation,
                             harness.rag)
    path = (args.proposals / item["exam_id"] / "answers" / model_folder(model, args.images, bare.name)
            / f"run{run}" / f"{slug(item['item_id'])}.json")
    if not path.exists():
        return None, f"no answer at {path}"
    source = read_json(path)
    expected = {**settings, "harness": bare.name, "harness_version": bare.version}
    differ = [key for key, value in expected.items() if source.get(key) != value]
    if differ:
        return None, f"{path} was given with other {', '.join(differ)}"
    # the bare strategy's one agent is "answer", the correct strategy's first "proposer" (bare.py, correct.py)
    return [{**request, "agent": "proposer"} for request in source["trace"] if request["agent"] == "answer"], str(path)


def solve_one(llm: LLM, args: argparse.Namespace, harness: harnesses.Harness, model: str, run: int,
              item: exam_items.ExamItem, out: Path) -> bool:
    """Let one model under test answer one question through the harness and save its answer, with the figures it
    hands in, if any, in <item>.figures/ next to it. Each agent of the harness has --max-tokens and --time-limit for
    all its requests together. Returns False if the answer failed, which a rerun retries.

    Without the sandbox, the requests made so far wait in <item>.partial.json, so that a rerun after a failed request,
    such as a continuation the server ended, resumes from them instead of sending them again (Session.chat); the file
    is used only if the question and the settings are still the same, and removed once the answer is saved."""
    label = f"{model} run{run} {item['exam_id']} {item['item_id']}"
    question = item["question"]  # everything the model under test may see
    sent = question["figures"] if args.images else []
    files = [Path(item["exam_dir"]) / file for file in sent]
    partial = partial_path(out)
    settings = {"question_hash": item["question_hash"], "harness": harness.name, "harness_version": harness.version,
                "prompt_version": prompts.PROMPT_VERSION, "images": args.images, "temperature": args.temperature,
                "max_tokens": args.max_tokens, "time_limit": args.time_limit}
    saved = read_json(partial) if partial.exists() and not harness.sandbox else {}
    replay = saved["trace"] if saved and all(saved.get(key) == value for key, value in settings.items()) else None
    proposal = None
    if getattr(args, "proposals", None):  # the proposer's requests come from an earlier bare answer
        proposed, source = proposal_trace(args, harness, model, run, item, settings)
        if proposed is None:  # no answer is better than one whose proposal was asked again, unpaired
            say(f"{label}: no proposal to take ({source})")
            return False
        proposal = {"from": source, "requests": len(proposed)}
        replay = replay or proposed  # a partial answer's trace already holds the proposal's requests
    try:
        session = harness.session(llm, model, item["item_id"], args.temperature, args.max_tokens, args.time_limit,
                                  files, replay, exam_id=item["exam_id"])
    except OSError as error:  # the sandbox did not start
        say(f"{label}: the sandbox did not start ({type(error).__name__}: {error})")
        return False
    if not harness.sandbox:
        session.on_request = lambda: write_json(partial, {**settings, "trace": session.trace})
    try:
        try:
            answer = harness.answer(item["item_id"], question, files, session)
        except Exception as error:  # noqa: BLE001  keep going; a rerun retries what is missing
            say(f"{label}: request failed ({type(error).__name__}: {error})")
            return False
        figures = []
        for name in answer.figures:  # copied out of the sandbox, which is deleted with the session
            target = out.with_name(f"{out.stem}{ANSWER_FIGURES}") / name.replace("/", "_")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(session.sandbox.path(name), target)  # type: ignore[union-attr, arg-type]
            figures.append(str(target.relative_to(out.parent)))
    finally:
        session.close()
    seconds = session.seconds  # without the time spent waiting for the rate limit or running code
    # how the request that wrote the answer ended
    finish_reason = next(request["finish_reason"] for request in reversed(session.trace)
                         if request["agent"] == answer.by)
    # and how its first request ended, which shows a cut-off that a later request, such as a continuation, made up for
    first_finish_reason = next(request["finish_reason"] for request in session.trace if request["agent"] == answer.by)
    text = strip_thinking(answer.text)
    agents = {agent: {"requests": sum(r["agent"] == agent for r in session.trace), "tokens": int(tokens),
                      "seconds": round(spent, 1)} for agent, (tokens, spent) in session.used.items()}
    record: exam_items.AnswerFile = {
        "exam_id": item["exam_id"], "item_id": item["item_id"], "model": model, "run": run,
        "course": question["course"], "temperature": args.temperature, "max_tokens": args.max_tokens,
        "time_limit": args.time_limit, "prompt_version": prompts.PROMPT_VERSION, "images": args.images, "figures_sent": sent,
        "question_hash": item["question_hash"],
        "created": now(), "seconds": round(seconds, 1),
        "finish_reason": finish_reason, "first_finish_reason": first_finish_reason, "usage": session.usage(),
        "answer": text, "raw_reply": answer.text,
        "harness": harness.name, "harness_version": harness.version, "figures": figures, "submitted_by": answer.by,
        "requests": len(session.trace), "agents": agents, "trace": session.trace, "code_runs": session.code_runs,
    }
    if proposal:
        proposal["replayed"] = sum(r["agent"] == "proposer" and bool(r.get("replayed")) for r in session.trace)
        record["proposal"] = proposal
        if proposal["replayed"] < proposal["requests"]:
            say(f"{label}: the proposer was asked again, since its messages differ from those of {proposal['from']}")
    write_json(out, record)
    partial.unlink(missing_ok=True)
    cut = {"length": ", cut off at max_tokens", "time": ", cut off at the time limit"}.get(finish_reason, "")
    replayed = sum(bool(request.get("replayed")) for request in session.trace)
    extra = (f", {len(session.trace)} requests" if len(session.trace) > 1 else "") + (
        f" ({replayed} from an earlier attempt)" if replayed else "") + (
        f", {len(session.code_runs)} code runs" if session.code_runs else "") + (
        f", {len(figures)} figure(s)" if figures else "")
    say(f"{label}: {len(text)} characters in {seconds:.0f}s{extra}{cut}")
    return True


def check_sandbox(harness: harnesses.Harness) -> None:
    """Stop before any request when the sandbox cannot start: Docker without the image, or a missing Apptainer file.
    Docker's image is tried by running it and importing every package of requirements.txt, since `docker image
    inspect` can miss an image that runs (Docker Desktop's containerd store), and an old image under the same tag would
    lack packages the model is told it has. The local backend is not isolated, so it is named on every start."""
    if harness.sandbox == "docker":
        modules = [harnesses.sandbox.IMPORT_NAMES.get(name, (name, name))[1] for name, _ in harnesses.sandbox.packages()]
        tried = subprocess.run(["docker", "run", "--rm", "--network", "none", harness.image, "python", "-c",
                                "import " + ", ".join(modules)], capture_output=True, text=True, check=False)
        if tried.returncode != 0:
            last = (tried.stderr.strip().splitlines() or ["no output"])[-1]
            sys.exit(f"The sandbox image {harness.image} does not run with every package of requirements.txt "
                     f"({last}); start Docker, or build the image with\n"
                     f"    docker build -t {harness.image} harnesses/sandbox")
    elif harness.sandbox == "apptainer" and not Path(harness.image).is_file():
        sys.exit(f"The sandbox image {harness.image} is not a file; pass the .sif file with --sandbox-image")
    elif harness.sandbox == "local":
        print("Warning: the local sandbox is not isolated: the models' code can read every file you can, the API key "
              "included. Use it for tests only.")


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
    harness = chosen_harness(args, args.sandbox_backend if args.sandbox else None)
    if harness.sandbox:
        check_sandbox(harness)
    if args.proposals and (harness.strategy.name != harnesses.Correct.name or harness.sandbox):
        sys.exit("--proposals goes with --harness correct, without the sandbox, whose state cannot be replayed")
    if harness.rag:  # answers named after the excerpts must all have had them
        missing = harness.rag.missing([f"{item['exam_id']}/{item['item_id']}" for item in items])
        if missing:
            sys.exit(f"{len(missing)} of the {len(items)} selected parts have no excerpts in {args.rag}, such as "
                     f"{missing[0]}; select only the parts of the courses its corpus covers, or retrieve for them first "
                     "with retrieval.py")
    tasks, skipped = [], 0
    # Run by run, so that a command stopped early has every model's first run, and within a run part by part with the
    # models in turn, so that the parallel requests are shared among the models' servers: all of them on one model
    # slowed its answers down until many reached the server's limit of ten minutes per request.
    for run in [args.run] if args.run else range(1, args.runs + 1):
        for item in items:
            for model in args.models:
                folder = (results / item["exam_id"] / "answers" / model_folder(model, args.images, harness.name)
                          / f"run{run}")
                out = folder / f"{slug(item['item_id'])}.json"
                if out.exists():
                    skipped += 1
                else:
                    tasks.append((model, run, item, out))
    answered = run_parallel(lambda task: solve_one(llm, args, harness, *task), tasks, args.parallel)
    print(f"{answered.count(True)} answered, {skipped} already there, {answered.count(False)} failed")


def ask_grader(llm: LLM, args: argparse.Namespace, item: exam_items.ExamItem, answer: str,
               answer_figures: list[Path] | None = None) -> tuple[exam_items.Grade | None, list[str], int, ReplyInfo]:
    """Ask the grader until its reply passes check_grade. Unless --no-schema is given, the request carries
    GRADE_SCHEMA, so the server only lets the grader write JSON of the right shape; check_grade still checks
    the points. The figures an answer handed in (answer_figures, only with --images) come after the question's and
    the solution's, named as the answer cites them. Returns (grade, problems, attempts, info), where info describes
    the last request."""
    rubric = item["grading"]["rubric"]
    question, solution = (item["question"]["figures"], item["grading"]["solution_figures"]) if args.images else ([], [])
    drawn = answer_figures or []
    urls = [images.file_url(Path(item["exam_dir"]) / file) for file in question + solution]
    urls += [images.file_url(file) for file in drawn]
    note = prompts.figures_note(len(question), len(solution),
                                named=[("the answer", [file.name for file in drawn])])
    messages = [
        {"role": "system", "content": prompts.GRADE_SYSTEM},
        {"role": "user", "content": prompts.with_figures(note + prompts.grade_user(item, answer), urls)},
    ]
    meta = {"allowed": [criterion["allowed"] for criterion in rubric]}
    schema = None if args.no_schema else exam_items.GRADE_SCHEMA
    problems: list[str] = []
    # until one succeeds
    info: ReplyInfo = {"usage": {}, "finish_reason": None, "reasoning_chars": 0, "reasoning": "", "seconds": 0}
    for attempt in range(1, args.attempts + 1):
        try:
            reply, info = llm.chat(args.model, messages, "grade", meta, temperature=args.temperature,
                                   max_tokens=args.max_tokens, response_format=schema)
        except Exception as error:  # noqa: BLE001  any failure is recorded and the request tried again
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
              answer_path: Path, out: Path) -> bool:
    """Grade one answer, with the figures it handed in, and save the grade. Returns False if no valid grade came back,
    which a rerun retries. An empty answer, cut off before the model wrote anything after its reasoning, gets 0
    without a request."""
    label = f"{answer['model']} run{answer['run']} {item['exam_id']} {item['item_id']}"
    figures = [answer_path.parent / file for file in answer.get("figures", [])]
    info: ReplyInfo = {"usage": {}, "finish_reason": None, "reasoning_chars": 0, "reasoning": "", "seconds": 0}
    if not answer["answer"].strip():
        grade, attempts = empty_grade(item["grading"]["rubric"]), 0
    else:
        if answer["model"] == args.model:
            say(f"{label}: warning, the grader is grading its own answer")
        found, problems, attempts, info = ask_grader(llm, args, item, answer["answer"], figures)
        if found is None:
            say(f"{label}: no valid grade after {attempts} attempts: {'; '.join(problems)}")
            return False
        grade = found
    points = sum(step["awarded"] for step in grade["steps"])
    maximum = item["question"]["points"]
    record: exam_items.GradeFile = {
        "exam_id": item["exam_id"], "item_id": item["item_id"], "solver_model": answer["model"],
        "solver_images": answer["images"], "solver_harness": answer.get("harness", BARE_HARNESS),
        "run": answer["run"], "grader_model": args.model,
        "grader_images": args.images, "grader_temperature": args.temperature,
        "schema": not args.no_schema, "prompt_version": prompts.PROMPT_VERSION,
        "grading_hash": item["grading_hash"], "answer_hash": answer_hash(answer["answer"], figures),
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
    tasks, skipped, stale, blind, drawn = [], 0, 0, 0, 0
    solvers = {slug(model) for model in args.solvers or []}
    for item in items:
        if item["grading"]["solution_figures"] and not args.images:
            blind += 1  # graded without the solution's figures, the grade would be a guess
            continue
        answers = results / item["exam_id"] / "answers"
        for path in sorted(answers.glob(f"*/run{args.run or '*'}/{slug(item['item_id'])}.json")):
            # By the answer's folder, which solve names after the model, before existing grades are counted, so that
            # other models' grades are not counted and their answers not even read.
            solver = path.relative_to(answers).parts[0].removesuffix(IMAGES_SUFFIX).split(HARNESS_SEPARATOR)[0]
            if solvers and solver not in solvers:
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
            if answer.get("figures") and not args.images:
                drawn += 1  # the grader would not see the figures the answer hands in
                continue
            tasks.append((item, answer, path, out))
    graded = run_parallel(lambda task: grade_one(llm, args, *task), tasks, args.parallel)
    print(f"{graded.count(True)} graded, {skipped} already there, {stale} answers to changed questions, "
          f"{graded.count(False)} failed")
    if blind:
        print(f"{blind} item(s) need the solution's figures and were left out; grade them with --images and a model "
              "that reads images")
    if drawn:
        print(f"{drawn} answer(s) hand in figures and were left out; grade them with --images and a model that reads "
              "images")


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
    look like a low score. A report holds the answers of one harness (--harness and its modifiers, bare alone by
    default), so that every chart and table made from it compares the models under the same harness."""
    results = open_results(args.results)
    items = exams.selected_items(args)
    harness = chosen_harness(args, "local" if args.sandbox else None).name
    rows, answers, prompt_versions = [], [], set()
    for item in items:
        exam = results / item["exam_id"]
        for path in sorted((exam / "answers").glob(f"*/run*/{slug(item['item_id'])}.json")):
            answer = read_json(path)
            if answer.get("harness", BARE_HARNESS) != harness:
                continue
            if answer.get("prompt_version"):  # the planted answers of the invented exam have none
                prompt_versions.add(answer["prompt_version"])
            if answer["question_hash"] == item["question_hash"]:  # an answer to today's question
                answers.append({"solver_model": answer["model"], "solver_images": answer["images"],
                                "run": answer["run"], "exam_id": item["exam_id"], "item_id": item["item_id"]})
        for path in sorted((exam / "grades").glob(f"*/*/run*/{slug(item['item_id'])}.json")):
            grade: exam_items.GradeFile = read_json(path)
            if grade.get("solver_harness", BARE_HARNESS) != harness:
                continue
            # grades/<grader>/<solver>/run<k>/<item>.json grades answers/<solver>/run<k>/<item>.json
            answer_path = exam / "answers" / Path(*path.relative_to(exam / "grades").parts[1:])
            answer: exam_items.AnswerFile | None = read_json(answer_path) if answer_path.exists() else None
            if (answer is None or answer["question_hash"] != item["question_hash"]
                    or grade["answer_hash"] != answer_hash(answer["answer"], [answer_path.parent / file for file
                                                                              in answer.get("figures", [])])):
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
        sys.exit(f"No grades of these items' answers through the {harness} harness yet. Run grade first.")
    if len(prompt_versions) > 1:
        print(f"Warning: these answers were given with {len(prompt_versions)} prompt versions "
              f"({', '.join(sorted(prompt_versions))}), which are not comparable; answer them again with one")
    through = "" if harness == BARE_HARNESS else HARNESS_SEPARATOR + harness
    folder = results / "_reports" / (exams.report_name(items, exams.filters(args)) + through)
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
        "allow_draft": args.allow_draft, "dataset_commit": exams.dataset_commit(), "harness": harness,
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


def add_harness_arguments(parser: argparse.ArgumentParser, purpose: str, solve: bool = False) -> None:
    """--harness, the strategy, --sandbox, --continuations with --continue-mode, and one switch per modifier, such as
    --concise, which together name the harness; solve also gets the sandbox's backend and image."""
    parser.add_argument("--harness", choices=sorted(harnesses.STRATEGIES), default=BARE_HARNESS,
                        help=f"the strategy: {purpose} (default: %(default)s, one request as in v2)")
    parser.add_argument("--sandbox", action="store_true",
                        help="let every agent run Python (numpy, scipy, sympy, matplotlib) to calculate and draw, in "
                             "one sandbox per answer shared by its agents")
    parser.add_argument("--continuations", type=int, default=0, metavar="N",
                        help="continue a request cut off at --time-limit in up to N further requests, each handed the "
                             "model's reasoning so far and given the budget of a bare answer (harness 1; default: 0, "
                             "no continuation)")
    parser.add_argument("--continue-mode", choices=prompts.CONTINUE_MODES, default="conclude",
                        help="conclude: the continuation answers at once, with thinking switched off; think: it goes "
                             "on reasoning, then answers (default: %(default)s)")
    parser.add_argument("--rag", type=Path, metavar="PASSAGES",
                        help="add each part's excerpts of course material from this passages.json, written by "
                             "retrieval.py, to every request; the harness is named after the retrieval")
    if solve:
        parser.add_argument("--sandbox-backend", choices=harnesses.BACKENDS, default="docker",
                            help="how the sandbox runs: docker on this computer, apptainer on Euler, local only for "
                                 "tests, since it is not isolated (default: %(default)s)")
        parser.add_argument("--sandbox-image", default=harnesses.DEFAULT_IMAGE,
                            help="the Docker image, or the Apptainer .sif file, built from "
                                 "harnesses/sandbox/Dockerfile (default: %(default)s)")
    for name, modifier in harnesses.MODIFIERS.items():
        parser.add_argument(f"--{name}", dest="modifiers", action="append_const", const=name, default=[],
                            help=f"apply the {name} modifier to every request ({modifier.__doc__ or name})")


def positive(kind: type) -> Callable[[str], float]:
    """An argparse type that accepts only numbers above 0, since a limit of 0 would make every request fail."""
    def parse(text: str) -> float:
        value = kind(text)
        if value <= 0:
            raise argparse.ArgumentTypeError(f"must be more than 0, not {text}")
        return value
    parse.__name__ = kind.__name__  # so that argparse calls a typo an invalid float or int value
    return parse


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Let models answer exams of the question database and grade their "
                                                 "answers with another model.")
    parser.add_argument("--env", default=str(DEFAULT_ENV),
                        help="file with API_BASE_URL and SWISSAI_RESEARCH_API_KEY (default: %(default)s)")
    parser.add_argument("--results", default=str(DEFAULT_RESULTS),
                        help="folder for the answers, grades and reports of every exam (default: %(default)s)")
    parser.add_argument("--timeout", type=positive(float),
                        help="seconds of silence after which a request is given up and counts as failed (default: "
                             "API_TIMEOUT_SECONDS of the --env file, or 600)")
    parser.add_argument("--fake", action="store_true",
                        help="use canned synthetic replies instead of real models, for testing")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("solve", help="let the models under test answer the items of the exams")
    exams.add_selection_arguments(p)
    p.add_argument("--models", required=True, type=model_list, help="comma-separated model names")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--run", type=int, help="answer only this run, such as 2, for example to run a harness and its "
                                           "baseline run by run in the same night (default: runs 1 to --runs)")
    p.add_argument("--temperature", type=float, help=TEMPERATURE_HELP)
    p.add_argument("--max-tokens", type=int, default=16000,
                   help="token limit per answer, including the model's reasoning (default: %(default)s)")
    p.add_argument("--time-limit", type=positive(float),
                   help="seconds after which an answer is cut off and kept as written, as at --max-tokens; CSCS "
                        "ends a request after five or ten minutes, depending on the model, and keeps nothing "
                        "(default: no limit)")
    p.add_argument("--parallel", type=int, default=1, help=PARALLEL_HELP)
    p.add_argument("--rate", type=int, help=RATE_HELP)
    p.add_argument("--images", action="store_true",
                   help="send each question's figures (models that read images only, see the vision command)")
    add_harness_arguments(p, "how the models answer, see harnesses/; the answers of any harness but bare alone go "
                             "into folders of their own, <model>~<harness>", solve=True)
    p.add_argument("--proposals", type=Path, metavar="RESULTS",
                   help="with --harness correct: take each proposal from the bare answer of the same model, run and "
                        "part in this results folder, given with the same continuation, excerpts and settings, so "
                        "that only the corrector is asked and both harnesses are compared on the same proposals; a "
                        "part without such an answer fails")
    p.set_defaults(func=cmd_solve)

    p = sub.add_parser("grade", help="grade every answer to the items of the exams with the grader model")
    exams.add_selection_arguments(p)
    p.add_argument("--model", required=True)
    p.add_argument("--attempts", type=positive(int), default=3)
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
    add_harness_arguments(p, "report on the answers of this harness only; any report but bare's goes into "
                             "_reports/<name>~<harness>")
    p.set_defaults(func=cmd_report)

    tools.add_parsers(sub)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
