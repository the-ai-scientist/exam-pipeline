"""Exam items: the reviewable text formats of the outline and the items, their checks, the question view, and the
grader's reply format and its check.

The TypedDicts describe the data that the steps pass on: Outline and Part for outline.txt, ExamItems and Item for
items.json, QuestionView and Question for questions.json, Grade for a grader's reply, and AnswerFile and GradeFile
for the files in answers/ and grades/. Every message names exercise labels, item IDs, line numbers, pages and
points only, never text from the exam or an answer, so console output stays safe to share.
"""

import math
import re
import unicodedata
from typing import TypedDict, TypeGuard, cast

# Writing systems that do not occur in ETH exams; a character from them inside an item is almost
# always a generation glitch, such as an Arabic letter in the middle of an English word.
FOREIGN_SCRIPTS = ("ARABIC", "HEBREW", "CYRILLIC", "CJK", "HIRAGANA", "KATAKANA", "HANGUL", "THAI", "DEVANAGARI")

QUESTION_FIELDS = ("id", "context", "question", "max_points")  # all that a model under test may see
TYPES = ("derivation", "explanation")
HEADER_KEYS = ("max_points", "type", "needs_review")

ITEM_RE = re.compile(r"^=== item (\S+) ===\s*$", re.IGNORECASE)
SECTION_RE = re.compile(r"^--- (context|question|solution|rubric) ---\s*$", re.IGNORECASE)
# An exercise and its pages, with its points if known: "3=8-9:10", "3=8-9" or "3=8".
PART_RE = re.compile(r"^(\S+?)\s*=\s*(\d+)\s*(?:-\s*(\d+))?\s*(?::\s*(\d+(?:\.\d+)?))?$")
# An exercise label as printed in the exam, such as 3, A1 or IV. It is short, so that a model cannot put exam
# text into the console output through a label, and it starts the IDs of the exercise's items.
LABEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.]{0,5}")


class RubricStep(TypedDict):
    points: float
    description: str  # what an answer must contain to earn these points


class Item(TypedDict):
    """One part of the exam that has its own points: one entry of items.json."""
    id: str  # such as "1a"
    max_points: float
    type: str  # "derivation" or "explanation"
    needs_review: bool
    context: str  # "" if the part has no separate introduction
    question: str
    solution: str
    rubric: list[RubricStep]


class ExamItems(TypedDict):
    """The whole exam once check_items has accepted it, as items.json contains it."""
    exam_id: str
    total_points: float  # the total on the cover page
    items: list[Item]


class Question(TypedDict):
    """The part of an item that a model under test may see (QUESTION_FIELDS)."""
    id: str
    context: str
    question: str
    max_points: float


class QuestionView(TypedDict):
    """The questions of the whole exam, as question_view returns them and questions.json contains them."""
    exam_id: str
    items: list[Question]


def is_number(value: object) -> TypeGuard[float]:
    """True for an int or a float, but not for True or False. TypeGuard tells the type checker that after
    `if is_number(x)`, x is a number and not None."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def points_of(items: list[Item]) -> float:
    """The points of the items together, leaving out a max_points that is not a number yet."""
    return sum(item["max_points"] for item in items if is_number(item["max_points"]))


def _number(text: str) -> float | None:
    """The number in the text, as an int if it is whole (so that it prints as 3, not 3.0), or None."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return int(value) if value.is_integer() else value


def parse_items_text(text: str) -> tuple[dict, list[str]]:
    """Parse the format of examples/synthetic_exam/items.txt. Returns (data, problems). data has the keys of
    ExamItems, but fields can be missing or wrong until check_items finds no problems in it."""
    data = {"exam_id": "", "total_points": None, "items": []}
    problems = []
    item = section = None
    for lineno, line in enumerate(text.splitlines(), 1):
        match = ITEM_RE.match(line)
        if match:
            item = {"id": match.group(1), "max_points": None, "type": "", "needs_review": False,
                    "context": [], "question": [], "solution": [], "rubric": []}
            data["items"].append(item)
            section = None
            continue
        if item is None:  # file header; other lines such as comments are ignored
            key, _, value = (part.strip() for part in line.partition(":"))
            if key == "exam":
                data["exam_id"] = value
            elif key == "total_points":
                data["total_points"] = _number(value)
            continue
        match = SECTION_RE.match(line)
        if match:
            section = match.group(1).lower()
            continue
        if section is not None:
            item[section].append((lineno, line))
            continue
        if not line.strip():
            continue
        key, sep, value = (part.strip() for part in line.partition(":"))
        if not sep or key not in HEADER_KEYS:
            problems.append(f"item {item['id']}, line {lineno}: expected one of {', '.join(HEADER_KEYS)} "
                            "before the first section")
        elif key == "max_points":
            item["max_points"] = _number(value)
        elif key == "type":
            item["type"] = value
        elif value.lower() in ("yes", "no"):
            item["needs_review"] = value.lower() == "yes"
        else:
            problems.append(f"item {item['id']}, line {lineno}: needs_review must be yes or no")

    for item in data["items"]:
        for name in ("context", "question", "solution"):
            item[name] = "\n".join(line for _, line in item[name]).strip()
        steps = []
        for lineno, line in item["rubric"]:
            if not line.strip():
                continue
            points, sep, description = (part.strip() for part in line.partition("|"))
            if not sep or _number(points) is None:
                problems.append(f"item {item['id']}, line {lineno}: rubric lines must look like '2 | description'")
                continue
            steps.append({"points": _number(points), "description": description})
        item["rubric"] = steps
    return data, problems


def check_items(data: dict) -> list[str]:
    """Check parsed items. Returns a list of problems; an empty list means the items are usable."""
    items = data["items"]
    if not items:
        return ["no items found (each item starts with a line like '=== item 1a ===')"]
    problems = []
    seen = set()
    for item in items:
        where = f"item {item['id']}"
        if item["id"] in seen:
            problems.append(f"{where}: duplicate ID")
        seen.add(item["id"])
        for name in ("question", "solution"):
            if not item[name]:
                problems.append(f"{where}: empty {name}")
        if item["question"] and item["question"] in item["context"]:
            problems.append(f"{where}: the context repeats the question; leave the context out if there is "
                            "no separate introduction")
        if item["type"] not in TYPES:
            problems.append(f"{where}: type must be one of {', '.join(TYPES)}")
        if not is_number(item["max_points"]) or item["max_points"] <= 0:
            problems.append(f"{where}: max_points must be a positive number")
        if not item["rubric"]:
            problems.append(f"{where}: empty rubric")
        elif any(step["points"] <= 0 or not step["description"] for step in item["rubric"]):
            problems.append(f"{where}: every rubric step needs positive points and a description")
        elif is_number(item["max_points"]):
            step_sum = sum(step["points"] for step in item["rubric"])
            if abs(step_sum - item["max_points"]) > 1e-9:
                problems.append(f"{where}: rubric steps add up to {step_sum:g}, not max_points {item['max_points']:g}")
        if item["needs_review"]:
            problems.append(f"{where}: still marked needs_review; check it against the exam and set it to no")
        fields = {name: item[name] for name in ("context", "question", "solution")}
        fields["rubric"] = " ".join(step["description"] for step in item["rubric"])
        for name, text in fields.items():
            scripts = sorted(foreign_scripts(text))
            if scripts:
                problems.append(f"{where}: characters from another writing system ({', '.join(scripts)}) in the "
                                f"{name}, probably a generation glitch")
    total = data["total_points"]
    item_sum = points_of(items)
    if total is None:
        problems.append("total_points is missing: add the exam's total from its cover page, so that a missing "
                        "item or rubric step shows up as a difference")
    elif abs(total - item_sum) > 1e-9:
        problems.append(f"items add up to {item_sum:g} points, not total_points {total:g}")
    return problems


def foreign_scripts(text: str) -> set[str]:
    """Names of the writing systems in FOREIGN_SCRIPTS that occur in the text."""
    found = set()
    for character in set(text):
        name = unicodedata.name(character, "")
        script = name.split(" ", 1)[0]
        if script in FOREIGN_SCRIPTS:
            found.add(script.lower())
    return found


def question_view(data: ExamItems) -> QuestionView:
    """Return the items with only the fields a model under test may see."""
    return {
        "exam_id": data["exam_id"],
        "items": [cast(Question, {field: item[field] for field in QUESTION_FIELDS}) for item in data["items"]],
    }


class Part(TypedDict):
    """One exercise of the outline: one request of decompose."""
    label: str  # as printed in the exam, such as "3" or "A1"; the IDs of its items start with it
    first_page: int  # page numbers of the PDF, as in the marker lines of extracted.txt
    last_page: int
    points: float | None  # None if the exam does not state them


class Outline(TypedDict):
    """The exercises of an exam, as outline.txt contains them and as the outline model replies with them."""
    total_points: float | None
    exercises: list[Part]


def parse_part(spec: str) -> Part | None:
    """Parse '3=8-9:10' (exercise 3 on pages 8 to 9, worth 10 points), '3=8-9' or '3=8'. None if malformed."""
    match = PART_RE.match(spec.strip())
    if not match:
        return None
    label, first, last, points = match.groups()
    return {"label": label, "first_page": int(first), "last_page": int(last or first),
            "points": _number(points) if points else None}


def parse_outline_text(text: str) -> tuple[dict, list[str]]:
    """Parse outline.txt: an optional total_points line and one line per exercise, such as '3=8-9:10'.
    Lines starting with # are comments. Returns (outline, problems); like parse_items_text, the outline is a
    plain dict until check_outline has found no problems in it."""
    outline: dict = {"total_points": None, "exercises": []}
    problems = []
    for lineno, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = (part.strip() for part in line.partition(":"))
        if key == "total_points" and sep:
            outline["total_points"] = _number(value)
            if outline["total_points"] is None:
                problems.append(f"line {lineno}: total_points must be a number")
            continue
        part = parse_part(line)
        if part is None:
            problems.append(f"line {lineno}: expected a line such as '3=8-9:10' (exercise 3 on pages 8 to 9, "
                            "10 points) or '3=8-9' when the exam gives no points")
        else:
            outline["exercises"].append(part)
    return outline, problems


def is_label(value: object) -> bool:
    """True for a string that LABEL_RE accepts as a whole."""
    return isinstance(value, str) and LABEL_RE.fullmatch(value) is not None


def _positive(value: object) -> bool:
    """True for a finite number above 0; NaN and infinity, which JSON replies can contain, are not points."""
    return is_number(value) and math.isfinite(value) and value > 0


def has_exercises(outline: object) -> bool:
    """True if the outline has a non-empty list of exercises, each an object: enough to write outline.txt."""
    exercises = outline.get("exercises") if isinstance(outline, dict) else None
    return isinstance(exercises, list) and bool(exercises) and all(isinstance(part, dict) for part in exercises)


def check_outline(outline: dict, pages: int | None) -> list[str]:
    """Check an outline, read from outline.txt, built from --part values or taken from the outline model's JSON
    reply. `pages` is the number of pages of the exam, or None if unknown. Returns a list of problems; an empty
    list means the outline is usable."""
    if not has_exercises(outline):
        return ["the outline lists no exercises"]
    exercises = outline["exercises"]
    problems = []
    seen = set()
    previous_first = 0
    for n, part in enumerate(exercises, 1):
        label = part.get("label")
        where = f"exercise {label}" if is_label(label) else f"exercise number {n}"
        if not is_label(label):
            problems.append(f"{where}: the label must be the exercise's number as printed, such as 3, A1 or IV, "
                            "with at most 6 letters, digits or dots")
        elif label in seen:
            problems.append(f"{where}: the label occurs twice")
        else:
            seen.add(label)
        first, last = part.get("first_page"), part.get("last_page")
        if not all(isinstance(page, int) and not isinstance(page, bool) for page in (first, last)):
            problems.append(f"{where}: first_page and last_page must be whole numbers")
        elif not 1 <= first <= last or (pages is not None and last > pages):
            problems.append(f"{where}: pages {first} to {last} are not a range within the exam's "
                            + (f"{pages} pages" if pages is not None else "pages"))
        else:
            if first < previous_first:
                problems.append(f"{where}: starts on page {first}, before the exercise listed above it")
            previous_first = first
        points = part.get("points")
        if points is not None and not _positive(points):
            problems.append(f"{where}: points must be a positive number, or left out if the exam gives none")
    total = outline.get("total_points")
    if total is not None and not _positive(total):
        problems.append("total_points must be a positive number, or left out if the exam gives none")
    elif total is not None and all(_positive(part.get("points")) for part in exercises):
        point_sum = sum(part["points"] for part in exercises)
        if abs(point_sum - total) > 1e-9:
            problems.append(f"the exercises add up to {point_sum:g} points, not total_points {total:g}")
    return problems


def _points_text(value: float) -> str:
    """A number as outline.txt writes it: 12 rather than 12.0, and otherwise every digit, so that reading the file
    back gives the same value and a sum that matched still matches."""
    return str(int(value)) if math.isfinite(value) and value == int(value) else repr(float(value))


def format_outline(outline: dict, hide: bool = False) -> str:
    """The outline in the format of outline.txt, which parse_outline_text reads. Writes whatever the outline
    contains, so that a person can correct what check_outline still reports. With hide=True, for the console,
    a label that is_label rejects is shown as #<n> and pages that are not whole numbers as ?, so that text a
    model wrote into them never reaches the screen."""
    total = outline.get("total_points")
    lines = [f"total_points: {_points_text(total)}" if is_number(total)
             else "# total_points: <the exam's total from its cover page>"]
    exercises = outline.get("exercises")
    for n, part in enumerate(exercises if isinstance(exercises, list) else [], 1):
        if not isinstance(part, dict):
            continue
        label, first, last, points = (part.get(key) for key in ("label", "first_page", "last_page", "points"))
        if hide:
            label = label if is_label(label) else f"#{n}"
            first, last = (page if isinstance(page, int) and not isinstance(page, bool) else "?"
                           for page in (first, last))
        pages = f"{first}" if first == last else f"{first}-{last}"
        lines.append(f"{label}={pages}" + (f":{_points_text(points)}" if is_number(points) else ""))
    return "\n".join(lines) + "\n"


# The shape of the outline model's reply. Points and the total may be null, because not every exam states them.
OUTLINE_SCHEMA = {"type": "json_schema", "json_schema": {"name": "outline", "strict": True, "schema": {
    "type": "object",
    "properties": {
        "total_points": {"type": ["number", "null"]},
        "exercises": {"type": "array", "items": {
            "type": "object",
            "properties": {"label": {"type": "string"}, "first_page": {"type": "integer"},
                           "last_page": {"type": "integer"}, "points": {"type": ["number", "null"]}},
            "required": ["label", "first_page", "last_page", "points"], "additionalProperties": False}},
    },
    "required": ["total_points", "exercises"], "additionalProperties": False}}}


class GradeStep(TypedDict):
    index: int  # 1 for the first step of the rubric
    awarded: float
    reason: str


class Grade(TypedDict):
    """A grader's reply, once check_grade has accepted it. GRADE_SCHEMA gives the server the same shape."""
    steps: list[GradeStep]  # one per rubric step, in the same order
    total: float
    flag_for_review: bool
    comment: str


# The shape of a grader reply, sent as response_format so that the server only lets the grader write JSON of
# this shape. Like the toolkit's output_schema, it fixes fields and types only: the number of steps and the
# points allowed in each step differ from item to item, and check_grade checks them.
GRADE_SCHEMA = {"type": "json_schema", "json_schema": {"name": "grade", "strict": True, "schema": {
    "type": "object",
    "properties": {
        "steps": {"type": "array", "items": {
            "type": "object",
            "properties": {"index": {"type": "integer"}, "awarded": {"type": "number"}, "reason": {"type": "string"}},
            "required": ["index", "awarded", "reason"], "additionalProperties": False}},
        "total": {"type": "number"},
        "flag_for_review": {"type": "boolean"},
        "comment": {"type": "string"},
    },
    "required": ["steps", "total", "flag_for_review", "comment"], "additionalProperties": False}}}


def check_grade(grade: dict, item: Item) -> list[str]:
    """Return a list of problems with a grader reply; an empty list accepts it.

    `grade` is the JSON object parsed from the grader's reply, which should have the shape of Grade:
        {"steps": [{"index": 1, "awarded": 1.0, "reason": "..."}, ...],
         "total": 2.5, "flag_for_review": false, "comment": "..."}
    `item` is the item from items.json; item["rubric"][k]["points"] is the maximum of step k + 1.

    A non-empty list is sent back to the grader, which gets another try (three in total by
    default). After that the answer stays ungraded and a rerun of `grade` retries it.
    The report adds up the "awarded" values of the steps. Problems must name step numbers
    and points only, never the reason text or anything from the exam.
    """
    steps = grade.get("steps") if isinstance(grade, dict) else None
    rubric = item["rubric"]
    if not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps):
        return ["'steps' must be a list of objects, one per step of the breakdown"]
    if len(steps) != len(rubric):
        return [f"expected {len(rubric)} steps, one per step of the breakdown, got {len(steps)}"]

    problems = []
    for n, (step, rubric_step) in enumerate(zip(steps, rubric), 1):
        maximum, awarded = rubric_step["points"], step.get("awarded")
        if step.get("index", n) != n:
            problems.append(f"step {n}: index should be {n}")
        if not is_number(awarded):
            problems.append(f"step {n}: awarded must be a number")
        elif not 0 <= awarded <= maximum:
            problems.append(f"step {n}: awarded {awarded:g} is outside 0 to {maximum:g}")
        elif awarded != maximum and abs(2 * awarded - round(2 * awarded)) > 1e-9:
            problems.append(f"step {n}: awarded {awarded:g} is not a multiple of 0.5")
    if not problems:
        step_sum = sum(step["awarded"] for step in steps)
        if not is_number(grade.get("total")) or abs(grade["total"] - step_sum) > 1e-6:
            problems.append(f"total must equal the sum of the awarded points, {step_sum:g}")
    if not isinstance(grade.get("flag_for_review"), bool):
        problems.append("flag_for_review must be true or false")
    return problems


class AnswerFile(TypedDict):
    """One answer of a model under test, as solve writes it to answers/<model>/run<k>/<item>.json."""
    item_id: str
    model: str
    run: int
    course: str
    temperature: float | None  # None: no temperature was sent, so the model's recommended setting applied
    max_tokens: int
    prompt_version: str
    created: str  # UTC time in ISO format
    seconds: float
    finish_reason: str | None  # "stop" when the model ended by itself, "length" when it was cut off at max_tokens
    usage: dict  # token counts as the server reports them
    answer: str  # the reply without its <think> block, which is what the grader sees
    raw_reply: str


class GradeFile(TypedDict):
    """One grade, as grade writes it to grades/<grader>/<model>/run<k>/<item>.json."""
    item_id: str
    solver_model: str
    run: int
    grader_model: str
    grader_temperature: float | None
    schema: bool  # whether the request carried GRADE_SCHEMA
    prompt_version: str
    created: str
    attempts: int
    usage: dict
    reasoning_chars: int  # length of the reasoning the server sent separately from the reply
    points: float  # the sum of the points awarded in grade["steps"]
    max_points: float
    flag_for_review: bool
    grade: Grade  # the grader's reply, as check_grade accepted it
