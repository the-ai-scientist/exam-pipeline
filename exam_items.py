"""Exam items: the reviewable text format, its checks, the question view, and the grader's reply format and its check.

Every message names item IDs, line numbers and points only, never text from the exam or an
answer, so console output stays safe to share.
"""

import re
import unicodedata

# Writing systems that do not occur in ETH exams; a character from them inside an item is almost
# always a generation glitch, such as an Arabic letter in the middle of an English word.
FOREIGN_SCRIPTS = ("ARABIC", "HEBREW", "CYRILLIC", "CJK", "HIRAGANA", "KATAKANA", "HANGUL", "THAI", "DEVANAGARI")

QUESTION_FIELDS = ("id", "context", "question", "max_points")  # all that a model under test may see
TYPES = ("derivation", "explanation")
HEADER_KEYS = ("max_points", "type", "needs_review")

ITEM_RE = re.compile(r"^=== item (\S+) ===\s*$", re.IGNORECASE)
SECTION_RE = re.compile(r"^--- (context|question|solution|rubric) ---\s*$", re.IGNORECASE)


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _number(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return int(value) if value.is_integer() else value


def parse_items_text(text):
    """Parse the format of examples/synthetic_exam/items.txt. Returns (data, problems)."""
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


def check_items(data):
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
    item_sum = sum(item["max_points"] for item in items if is_number(item["max_points"]))
    if total is None:
        problems.append("total_points is missing: add the exam's total from its cover page, so that a missing "
                        "item or rubric step shows up as a difference")
    elif abs(total - item_sum) > 1e-9:
        problems.append(f"items add up to {item_sum:g} points, not total_points {total:g}")
    return problems


def foreign_scripts(text):
    """Names of the writing systems in FOREIGN_SCRIPTS that occur in the text."""
    found = set()
    for character in set(text):
        name = unicodedata.name(character, "")
        script = name.split(" ", 1)[0]
        if script in FOREIGN_SCRIPTS:
            found.add(script.lower())
    return found


def question_view(data):
    """Return the items with only the fields a model under test may see."""
    return {
        "exam_id": data["exam_id"],
        "items": [{field: item[field] for field in QUESTION_FIELDS} for item in data["items"]],
    }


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


def check_grade(grade, item):
    """Return a list of problems with a grader reply; an empty list accepts it.

    `grade` is the JSON object parsed from the grader's reply, which should look like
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
