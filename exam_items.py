"""The data that the steps pass on, and the grader's reply format and its check.

The TypedDicts describe it: ExamItem, with Question, Grading and Criterion, for one part of an exam as exams.py
reads it from the question database; Grade for a grader's reply; AnswerFile and GradeFile for the files in answers/
and grades/. Every message names step numbers and points only, never text from the exam or an answer, so console
output stays safe to share.
"""

from typing import NotRequired, TypedDict, TypeGuard


class Criterion(TypedDict):
    """One criterion of a part's rubric, as problemdb stores it, with the scores a grader may award."""
    id: str  # stable within the part, such as "formula"
    points: float
    criterion: str  # what the answer must contain for these points
    allowed: list[float]  # problemdb.score_grid: the criterion's allowed list, or the multiples of 0.5 up to its points


class Question(TypedDict):
    """What a model under test sees of one part. exams.py takes every field from problemdb's solver view."""
    course: str
    instructions: str  # the exam's instructions to the students; may be empty
    context: str  # the problem's introduction, shared by its parts; may be empty
    prompt: str
    points: float  # what the answer is graded out of: the points of the criteria that are not excluded
    figures: list[str]  # question figures, as paths relative to the exam folder


class Grading(TypedDict):
    """What the grader sees on top of the question."""
    solution: str  # the official solution
    notes: str  # the exam's grading conventions, which only the grader sees; may be empty
    rubric: list[Criterion]  # the criteria that are not excluded, in order
    solution_figures: list[str]  # paths relative to the exam folder


class ExamItem(TypedDict):
    """One part of an exam that can be graded: one request of solve per model and run, one of grade per answer."""
    exam_id: str  # such as hydrology_2019_hs
    item_id: str  # such as 1.a, unique within the exam
    problem: str  # the label of the problem the part belongs to, such as 1; its parts share an introduction
    exam_dir: str  # the exam's folder in the question database
    language: str  # de or en
    answer_type: list[str]  # derivation, explanation, choice and drawing, as many as apply, sorted
    status: str  # draft or reviewed
    question: Question
    grading: Grading
    question_hash: str  # changes when anything in question changes, including a figure file
    grading_hash: str  # the same for grading


def is_number(value: object) -> TypeGuard[float]:
    """True for an int or a float, but not for True or False. TypeGuard tells the type checker that after
    `if is_number(x)`, x is a number and not None."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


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


def scores_text(scores: list[float]) -> str:
    """Scores as the grader reads them: "0, 0.5, 1"."""
    return ", ".join(f"{score:g}" for score in scores)


def check_grade(grade: dict, rubric: list[Criterion]) -> list[str]:
    """Return a list of problems with a grader reply; an empty list accepts it.

    `grade` is the JSON object parsed from the grader's reply, which should have the shape of Grade:
        {"steps": [{"index": 1, "awarded": 1.0, "reason": "..."}, ...],
         "total": 2.5, "flag_for_review": false, "comment": "..."}
    `rubric` is the item's list of criteria; rubric[k]["allowed"] lists the scores step k + 1 may get.

    A non-empty list is sent back to the grader, which gets another try (three in total by
    default). After that the answer stays ungraded and a rerun of `grade` retries it.
    The report adds up the "awarded" values of the steps. Problems must name step numbers
    and points only, never the reason text or anything from the exam.
    """
    steps = grade.get("steps") if isinstance(grade, dict) else None
    if not isinstance(steps, list) or not all(isinstance(step, dict) for step in steps):
        return ["'steps' must be a list of objects, one per step of the breakdown"]
    if len(steps) != len(rubric):
        return [f"expected {len(rubric)} steps, one per step of the breakdown, got {len(steps)}"]

    problems = []
    for n, (step, criterion) in enumerate(zip(steps, rubric), 1):
        awarded = step.get("awarded")
        if step.get("index", n) != n:
            problems.append(f"step {n}: index should be {n}")
        if not is_number(awarded):
            problems.append(f"step {n}: awarded must be a number")
        elif not any(abs(awarded - score) <= 1e-9 for score in criterion["allowed"]):
            problems.append(f"step {n}: awarded {awarded:g} is not one of the allowed scores "
                            f"{scores_text(criterion['allowed'])}")
    if not problems:
        step_sum = sum(step["awarded"] for step in steps)
        if not is_number(grade.get("total")) or abs(grade["total"] - step_sum) > 1e-6:
            problems.append(f"total must equal the sum of the awarded points, {step_sum:g}")
    if not isinstance(grade.get("flag_for_review"), bool):
        problems.append("flag_for_review must be true or false")
    return problems


class AnswerFile(TypedDict):
    """One answer of a model under test, as solve writes it to <exam_id>/answers/<model>/run<k>/<item>.json."""
    exam_id: str
    item_id: str
    model: str
    run: int
    course: str
    temperature: float | None  # None: no temperature was sent, so the model's recommended setting applied
    max_tokens: int
    time_limit: NotRequired[float | None]  # seconds after which the answer was cut off; missing before November 2026
    prompt_version: str
    images: bool  # whether solve --images sent the question's figures
    figures_sent: list[str]  # the figure files sent, as paths relative to the exam folder
    question_hash: str  # the item's question_hash when it was asked; grade and report compare it with today's
    created: str  # UTC time in ISO format
    seconds: float
    finish_reason: str | None  # "stop" when the model ended by itself, "length" when it was cut off at max_tokens,
    # "time" when it was cut off at the time limit
    usage: dict  # token counts as the server reports them
    answer: str  # the reply without its <think> block, which is what the grader sees
    raw_reply: str
    # The fields below are missing in answers given before the harnesses (baseline v2), which were the bare harness.
    harness: NotRequired[str]  # the harness that gave the answer, see harnesses.py
    harness_version: NotRequired[str]
    # how the first request of the agent that wrote the answer ended, which shows a cut-off that a later request, such
    # as a continuation, made up for; finish_reason is how its last request ended (since 25 Nov 2026)
    first_finish_reason: NotRequired[str | None]
    figures: NotRequired[list[str]]  # the figures the answer hands in, relative to this file's folder
    submitted_by: NotRequired[str]  # the agent that wrote the answer, such as "answer", "corrector" or "judge"
    requests: NotRequired[int]  # requests the harness sent for this answer
    agents: NotRequired[dict[str, dict]]  # per agent: its requests, tokens and seconds
    trace: NotRequired[list[dict]]  # every request: agent, messages (without the images), reply, reasoning, finish,
    # usage, seconds
    code_runs: NotRequired[list[dict]]  # every run of code in the sandbox: agent, code, output, error, files, seconds
    proposal: NotRequired[dict]  # with solve --proposals: the bare answer the proposal was taken from ("from"), its
    # requests ("requests") and how many of them the proposer replayed instead of sending ("replayed")


class GradeFile(TypedDict):
    """One grade, as grade writes it to <exam_id>/grades/<grader>/<model>/run<k>/<item>.json."""
    exam_id: str
    item_id: str
    solver_model: str
    solver_images: bool  # whether the answer was given with the question's figures
    solver_harness: NotRequired[str]  # the harness that gave the answer; missing before the harnesses, which was bare
    run: int
    grader_model: str
    grader_images: bool  # whether grade --images sent the question's and the solution's figures
    grader_temperature: float | None
    schema: bool  # whether the request carried GRADE_SCHEMA
    prompt_version: str
    grading_hash: str  # the item's grading_hash when it was graded; report compares it with today's
    answer_hash: str  # common.text_hash of the answer that was graded
    criteria: list[str]  # the IDs of the criteria that grade["steps"] scores, in the same order
    created: str
    attempts: int  # 0 for an empty answer, which is graded 0 without a request
    seconds: NotRequired[float]  # of the last request; missing before November 2026
    usage: dict
    reasoning_chars: int  # length of the reasoning the server sent separately from the reply
    points: float  # the sum of the points awarded in grade["steps"]
    max_points: float
    flag_for_review: bool
    grade: Grade  # the grader's reply, as check_grade accepted it
