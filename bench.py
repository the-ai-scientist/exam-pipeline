"""Comparing models in the decomposer's role: how well they outline and decompose exams, not how well they answer
them, which is what the benchmark itself measures. Registered on pipeline.main by add_parsers:

    decomposer-bench   copies of several exams in one folder; each model outlines and decomposes them in its own
                       thread, with the exam's own checked outline as reference
    decomposer-report  score and rank the models -> results/outline.csv, decompose.csv, decompose_exercises.csv
                       and charts (figures.py)

outline and decompose send the official solutions, so decomposer-bench accepts only models run by CSCS.
"""

import argparse
import difflib
import re
import shutil
import signal
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import exam_items
import figures
from common import (IMAGES_SUFFIX, draft_folder, model_list, now, open_workspace, page_count, page_image, read_json,
                    slug, write_csv, write_json)
from llm import CSCS_PREFIX, LLM, is_cscs

PIPELINE = Path(__file__).resolve().parent / "pipeline.py"


BENCH_CAVEAT = ("Comparison of decomposers: how well models outline and decompose the exams, not how well they answer "
                "them.\nNote: labels, points, totals, usable exercises and agreement come from the exam. Page ranges "
                "where exercises share a page, rubric steps, item IDs and wording follow the references, which were "
                "made by correcting Kimi K2.7 Code's output, so they favour that model (see docs/steps.md).")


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
        absent = sorted(n for n in needed if not page_image(source, n).exists())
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
    others = [model for model in modes if not is_cscs(model)]  # stricter than the steps: no local models either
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
    return folder_name.removesuffix(IMAGES_SUFFIX).removeprefix(slug(CSCS_PREFIX))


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
    folders = set(bench_folders(exam_dir / "draft_parts")) | {exam_dir / "draft_parts" / name for name in planned}
    folders = sorted(folders, key=lambda path: path.name)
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
        mode = "images" if folder.name.endswith(IMAGES_SUFFIX) else "text"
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
                points = exam_items.points_of(items)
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


def rank_decomposers(decomposes: list[dict]) -> list[dict]:
    """One entry per model and mode over all exams, best first: by the mean share of usable exercises per exam, so
    that each exam counts once however many exercises it has, then by fewer tokens."""
    ranking: dict[tuple[str, str], dict] = {}
    for row in decomposes:
        entry = ranking.setdefault((row["model"], row["mode"]), {
            "model": row["model"], "mode": row["mode"], "exams": 0, "share_sum": 0.0, "exercises": 0, "drafted": 0,
            "usable": 0, "tokens": 0, "minutes": 0.0})
        entry["exams"] += 1
        entry["share_sum"] += row["usable"] / row["exercises"] if row["exercises"] else 0
        for key in ("exercises", "drafted", "usable", "tokens", "minutes"):
            entry[key] += row[key]
    for entry in ranking.values():
        entry["mean_share"] = round(entry.pop("share_sum") / entry["exams"], 3)
        entry["minutes"] = round(entry["minutes"], 1)
    return sorted(ranking.values(), key=lambda entry: (-entry["mean_share"], entry["tokens"]))


def rank_outliners(outlines: list[dict]) -> list[dict]:
    """One entry per model over all exams, best first: by the mean share of usable lines per exam, then by fewer
    tokens."""
    ranking: dict[str, dict] = {}
    for row in outlines:
        entry = ranking.setdefault(row["model"], {"model": row["model"], "exams": 0, "written": 0, "share_sum": 0.0,
                                                  "tokens": 0})
        entry["exams"] += 1
        entry["written"] += row["written"] == "yes"
        entry["share_sum"] += row["usable"] or 0
        entry["tokens"] += row["tokens"] or 0
    for entry in ranking.values():
        entry["mean_share"] = round(entry.pop("share_sum") / entry["exams"], 3)
    return sorted(ranking.values(), key=lambda entry: (-entry["mean_share"], entry["tokens"]))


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
        folders = [draft_folder(exam_dir, model, mode == "images").name for model, modes in planned.items()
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
    decomposers, outliners = rank_decomposers(decomposes), rank_outliners(outlines)
    charts = figures.write_bench_figures(results, decomposes, decomposers, outlines, outliners)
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

    print("\nDecompose, all exams, ranked by the mean share of usable exercises per exam:")
    print_table(decomposers, [("model", "model"), ("mode", "mode"), ("mean_share", "per exam"), ("exams", "exams"),
                              ("usable", "usable"), ("exercises", "of"), ("drafted", "drafted"), ("tokens", "tokens"),
                              ("minutes", "min")])
    print("\nOutline, all exams, ranked by the mean share of usable lines per exam (right exercise, pages covering, "
          "points):")
    print_table(outliners, [("model", "model"), ("mean_share", "usable"), ("written", "written"), ("exams", "of exams"),
                            ("tokens", "tokens")])
    print(f"\n-> {results}/outline.csv, decompose.csv and decompose_exercises.csv; charts: "
          f"{', '.join(chart.name for chart in charts)}")


def cmd_decomposer_report(args: argparse.Namespace) -> None:
    report_bench(open_workspace(args.bench, args.fake))


def add_parsers(sub: argparse._SubParsersAction) -> None:
    """Register decomposer-bench and decomposer-report on the subparsers of pipeline.main."""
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
    p.add_argument("--attempts", type=int, default=3,
                   help="requests per outline and per exercise (default: %(default)s)")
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
