"""One agent answering: the loop every strategy uses for each of its agents.

Without the sandbox, an agent sends one request and its reply is its answer, so the bare strategy sends exactly the
request of baseline v2. With the sandbox, the agent's system message gets prompts.TOOLS_NOTE, which names the
question's figures, and the first ```python block of each reply is run; the output, the errors and the images the code
saved go back to the model in the next message. The reply is ended as soon as that block is written (end_of_round),
since some models would otherwise write the output themselves and carry on with it. A reply that degenerates into
repetition, as Gemma's do, is ended where the repetition starts and cut there. A reply with neither code nor
"## Final answer" ends the loop, unless the model has run code before or wrote code in another form: then it is
reminded once (prompts.NO_CODE_NOTE) that only ```python blocks run. A reply with "## Final answer" has every one of its blocks run, in
order, so that the figures it cites exist. The loop ends with such a reply or a reply without code. When a final
answer cites files that do not exist, the model is told once and may create them. The code is plain text rather than
tool calls, which not every server enables; LLM.chat writes a native tool call out as such a block, so both work.

The agent's code rounds get the budget of a bare answer, so tools buy no extra time. When it is spent, when a round is
cut off, when the model has run code MAX_RUNS times, or when its last reply was only code, one closing request
follows (prompts.CLOSING_REQUEST): with reasoning switched off, the list of the files its code saved, and CLOSING
tokens and seconds of its own on top of the budget, so that work already done is always handed in. Code in that reply
is not run. So does an empty reply, and one that degenerated. A closing request that fails is kept in the trace with
its error.

With the continuation (continuation.py), a request cut off at the time limit is continued with the model's reasoning
so far: without the sandbox in a new request, and with the sandbox by the closing request, which then gets that
reasoning and the budget of a bare answer instead of CLOSING.

The answer an agent hands in is its last reply with "## Final answer", all of it, as without the sandbox the whole
reply is, since models write their work before the heading and often only a summary after it; earlier rounds, with
their false starts, are left out, as the prompt says that the final answer must be complete. An agent that never
wrote one hands in everything it wrote, all its replies in order. Its code blocks are left out,
since the prompt tells the model that code is not graded, and a grader shown plotting code takes it for a drawing; the
results must stand in the text or in a figure it hands in.
"""

import re
from pathlib import Path

import images
import prompts
from common import strip_thinking
from exam_items import Question
from harnesses.base import Answer, BudgetSpent, Session
from harnesses.continuation import handover_reasoning
from harnesses.sandbox import MEMORY, PYTHON_VERSION, Run, Sandbox, libraries
from llm import Message

MAX_RUNS = 8  # runs of code per agent
CLOSING = (2000, 60.0)  # tokens and seconds of the closing request, on top of the agent's budget
MAX_IMAGES = 4  # images shown back after one run
MAX_OUTPUT = 6000  # characters of printed output shown back after one run
FINAL = "## Final answer"
CODE = re.compile(r"```python[^\n]*\n(.*?)```", re.DOTALL)
UNCLOSED_CODE = re.compile(r"```python[^\n]*\n(?:(?!```).)*\Z", re.DOTALL)  # a block a cut-off reply left open
FIGURE = re.compile(r"\[figure:\s*([^\]\s]+)\s*\]")
IMAGE_NAME = re.compile(r"[\"']([^\"'\s]+\.(?:png|jpe?g))[\"']", re.IGNORECASE)  # image files the code names
OTHER_CODE = re.compile(r"<(?:calculation|code|python|execute|tool_call)>|```py\s*\n")  # code the loop does not run
WORD = re.compile(r"\S+")
REPEAT_WINDOW, REPEAT_STEP, REPEAT_RATIO = 200, 50, 0.12  # words; distinct words per word below which text repeats


def question_messages(item_id: str, question: Question, figures: list[Path]) -> list[Message]:
    """The request of baseline v2: SOLVE_SYSTEM, then the question's figures and the question."""
    text = prompts.figures_note(len(figures)) + prompts.solve_user(item_id, question)
    return [
        {"role": "system", "content": prompts.SOLVE_SYSTEM.format(course=question["course"])},
        {"role": "user", "content": prompts.with_figures(text, [images.file_url(file) for file in figures])},
    ]


def respond(session: Session, agent: str, messages: list[Message]) -> Answer:
    """Let one agent answer the messages, with the sandbox if the session has one. Raises BudgetSpent only when the
    agent's budget was spent before its first request."""
    sandbox = session.sandbox
    if sandbox is None:
        reply, info = session.chat(messages, agent)
        if session.continuation:  # a reply cut off at the time limit is continued with its reasoning
            reply, _ = session.continuation.run(session, agent, messages, reply, info)
        return Answer(reply, [], agent)
    note = prompts.TOOLS_NOTE.format(python=PYTHON_VERSION, libraries=libraries(), output=MAX_OUTPUT, images=MAX_IMAGES,
                                     timeout=f"{sandbox.timeout:g}", memory=MEMORY, runs=MAX_RUNS,
                                     figures=_figures_sentence(sandbox))
    messages = [{**messages[0], "content": messages[0]["content"] + "\n\n" + note}, *messages[1:]]
    runs, written, warned, reminded = 0, [], False, False  # written: the agent's replies so far, without reasoning
    while True:
        stop = _Stop()
        try:
            reply, info = session.chat(messages, agent, stop=stop)
        except BudgetSpent:
            if not written and not session.trace:  # the agent never had a budget to begin with
                raise
            return _close(session, agent, messages, written)
        text, repeated = _without_repetition(strip_thinking(reply))
        degenerate = stop.repeated or repeated
        if degenerate:
            session.trace[-1]["degenerate"] = True
        if text:
            written.append(text)
            messages = [*messages, {"role": "assistant", "content": text}]
        # Cut off at the budget, maybe in the middle of a round, empty, or degenerated: the closing request follows.
        if info["finish_reason"] != "stop" or not text or degenerate:
            return _close(session, agent, messages, written)
        code = CODE.findall(text)
        final = FINAL in text
        if not code and not final and not reminded and (runs or OTHER_CODE.search(text)):
            reminded = True
            messages = [*messages, {"role": "user", "content": prompts.NO_CODE_NOTE}]
            continue
        parts: list[str] = []
        urls: list[str] = []
        for piece in code if final else code[:1]:  # a final reply's code makes the figures it cites
            if runs >= MAX_RUNS:
                break
            run = sandbox.run(piece, agent)
            session.code_runs.append(run)
            runs += 1
            shown, images_shown = _feedback(sandbox, run)
            parts += shown
            urls += images_shown
        if len(code) > 1 and not final:
            parts.append(f"Only the first of your {len(code)} code blocks was run; send one block per message.")
        if final or not code:
            answer = final_answer(session, written, agent)
            if not answer.text.replace(FINAL, "").strip():  # only code, which is not graded, and the heading
                return _close(session, agent, messages, written)
            missing = [name for name in dict.fromkeys(FIGURE.findall(answer.text)) if name not in answer.figures]
            if not missing or warned or runs >= MAX_RUNS:
                return answer
            warned = True
            parts.append(f"Your answer cites {', '.join(missing)}, which your code has not saved. Create them "
                         f'with one code block, or leave out the citations. Then write your final answer again after "{FINAL}": '
                         "complete, with all its steps and results, since only that last version is graded.")
        if runs >= MAX_RUNS:
            return _close(session, agent, messages, written)
        messages = [*messages, {"role": "user", "content": prompts.with_figures("\n\n".join(parts), urls)}]


def end_of_round(text: str) -> int | None:
    """Where a reply in progress should end: just after its first ```python block, unless "## Final answer" comes
    before the block, so that the model waits for the output of its code rather than writing one it invents, as
    DeepSeek does, for dozens of rounds within one reply. A final reply goes on, since its blocks make the figures it
    cites. Code within reasoning written into the reply, <think>…</think>, does not count. For LLM.chat's stop."""
    start = text.rfind("</think>")
    if start < 0:
        if "<think>" in text:
            return None
        start = 0
    block = CODE.search(text, start)
    if block is None or FINAL in text[start:block.start()]:
        return None
    return block.end()


def repetition_start(text: str) -> int | None:
    """Where text that ends in repetition starts repeating, or None when its last REPEAT_WINDOW words do not repeat:
    fewer than REPEAT_RATIO distinct words per word. It goes back window by window while they repeat. Normal text,
    LaTeX included, has about half; in every answer kept so far, only Gemma's token salad and loops come below it."""
    start = max(0, len(text) - 80_000)  # the end of the text is enough, since a repetition rarely ends
    words = [(word.start(), word.group()) for word in WORD.finditer(text, start)]

    def repeats(first: int) -> bool:
        window = [word for _, word in words[first:first + REPEAT_WINDOW]]
        return len(set(window)) < REPEAT_RATIO * REPEAT_WINDOW

    first = len(words) - REPEAT_WINDOW
    if first < 0 or not repeats(first):
        return None
    while first - REPEAT_STEP >= 0 and repeats(first - REPEAT_STEP):
        first -= REPEAT_STEP
    while first > 0 and repeats(first - 1):  # then word by word, so that none of the repetition is left
        first -= 1
    return words[first][0]


def _without_repetition(text: str) -> tuple[str, bool]:
    """The text without the repetition it ends in, and whether it had any."""
    start = repetition_start(text)
    return (text, False) if start is None else (text[:start].rstrip(), True)


class _Stop:
    """LLM.chat's stop for one round of the sandbox: at the repetition a reply degenerates into, which it remembers,
    or after the reply's code."""

    def __init__(self) -> None:
        self.repeated = False

    def __call__(self, text: str) -> int | None:
        start = repetition_start(text)
        if start is not None:
            self.repeated = True
            return start
        return end_of_round(text)


def _close(session: Session, agent: str, messages: list[Message], written: list[str]) -> Answer:
    """The closing request: the conversation so far, then CLOSING_REQUEST with the files the code saved, with reasoning
    switched off and the CLOSING allowance. Its reply is added to what the agent wrote, and its code is not run; if it
    fails, the agent hands in what it wrote before. With the continuation, an agent whose last request was cut off at
    the time limit gets that request's reasoning handed over and the budget of a bare answer instead of CLOSING
    (continuation.py)."""
    sandbox = session.sandbox
    files = sandbox.saved() if sandbox else []
    saved = (f"Your code saved {', '.join(files)}; cite those you want graded as [figure: <file>.png]." if files
             else "Your code saved no figures.")
    closing, allowance = prompts.CLOSING_REQUEST.format(saved=saved), CLOSING
    reasoning = handover_reasoning(session, agent) if session.continuation else None
    if reasoning is not None:  # its replies so far are in the conversation already, so only the reasoning is added
        allowance = session.budget()
        if reasoning.strip():
            closing = prompts.handover_text(reasoning).lstrip() + "\n\n" + closing
    request = {"role": "user", "content": closing}
    if messages[-1]["role"] == "user":  # two messages of the same role in a row would confuse some chat templates
        request = {"role": "user", "content": _merged(messages[-1]["content"], request["content"])}
        messages = messages[:-1]
    try:
        reply, _ = session.chat([*messages, request], agent, allowance=allowance, thinking=False)
        if reasoning is not None:
            session.trace[-1]["continuation"] = 1
    except Exception as error:  # noqa: BLE001  the answer so far is better than none
        reply = ""
        problem = f"{type(error).__name__}: {error}"
        print(f"  {session.model} {session.item_id}: the closing request of the {agent} failed ({problem})",
              flush=True)
        session.trace.append({"agent": agent, "messages": [], "reply": "", "reasoning": "", "finish_reason": None,
                              "usage": {}, "seconds": 0.0, "error": problem})
    text, _ = _without_repetition(strip_thinking(reply))
    if text:
        written.append(text)
    if not written:
        raise BudgetSpent(f"the {agent} wrote nothing, not even in its closing request")
    return final_answer(session, written, agent)


def _merged(content: str | list[dict], text: str) -> str | list[dict]:
    """A user message's content with more text at its end, whether it is plain text or parts with images."""
    if isinstance(content, str):
        return content + "\n\n" + text
    return [*content, {"type": "text", "text": text}]


def _figures_sentence(sandbox: Sandbox) -> str:
    """The question's figures as the model is told them: their files and sizes in pixels, and how to draw on one."""
    if not sandbox.figures:
        return "This question has no figures."
    files = []
    for name in sandbox.figures:
        size = sandbox.sizes.get(name)
        files.append(f"figures/{name}" + (f" ({size[0]} × {size[1]} pixels)" if size else ""))
    return (f"The question's figures are {', '.join(files)}, also in the working folder under the same names. "
            f"show_figure(\"{sandbox.figures[0]}\") draws one with a "
            "pixel grid and returns the matplotlib axes, so that you can draw on top of it in its pixel coordinates, "
            "with y pointing down; then save it with plt.savefig.")


def _feedback(sandbox: Sandbox, run: Run) -> tuple[list[str], list[str]]:
    """What a run sends back to the model: its output, its error and the images it saved, as text and image URLs."""
    output = run["stdout"][:MAX_OUTPUT] + ("\n[output cut]" if len(run["stdout"]) > MAX_OUTPUT else "")
    parts = [f"Output:\n```\n{output}```" if output else "No output."]
    if run["error"]:
        parts.append(f"Error:\n```\n{run['error']}```")
    missing = [name for name in dict.fromkeys(IMAGE_NAME.findall(run["code"])) if not sandbox.path(name)
               and name not in run["files"]]
    if missing:  # such as a guessed path to a question figure, which some libraries read as None without an error
        parts.append(f"Note: {', '.join(missing)} do{'es' if len(missing) == 1 else ''} not exist in the sandbox. "
                     + (f"The question's figures are {', '.join('figures/' + name for name in sandbox.figures)}."
                        if sandbox.figures else "This question has no figures."))
    shown = [name for name in run["files"] if sandbox.path(name)][:MAX_IMAGES]
    urls = [images.file_url(path) for name in shown if (path := sandbox.path(name))]
    if shown:
        parts.append(f"Images saved: {', '.join(shown)}, shown above in this order.")
    return parts, urls


def final_answer(session: Session, written: list[str], agent: str) -> Answer:
    """The agent's last reply with "## Final answer", or everything it wrote if none has it, without code blocks, and
    the sandbox files it cites as [figure: <file>] that exist."""
    handed_in = [text for text in written if FINAL in text][-1:] or written
    without_code = [UNCLOSED_CODE.sub("", CODE.sub("", text)) for text in handed_in]
    text = re.sub(r"\n{3,}", "\n\n", "\n\n".join(without_code)).strip()
    sandbox = session.sandbox
    cited = dict.fromkeys(FIGURE.findall(text))  # in order, each once
    return Answer(text, [name for name in cited if sandbox and (path := sandbox.path(name))
                         and not sandbox.is_question_figure(path)], agent)


def review_messages(item_id: str, question: Question, figures: list[Path], session: Session, request: str,
                    candidates: list[tuple[str, Answer]]) -> list[Message]:
    """The request of an agent that reviews the answers of others, such as the corrector or the judge: the question
    with its figures, then the request, which already holds the candidates' texts, and every candidate's figures
    after the question's, named by whose they are."""
    sandbox = session.sandbox
    named = [(whose, answer.figures) for whose, answer in candidates]
    files = [path for _, answer in candidates for name in answer.figures if sandbox and (path := sandbox.path(name))]
    text = (prompts.figures_note(len(figures), named=named) + prompts.solve_user(item_id, question) + "\n\n"
            + request)
    return [
        {"role": "system", "content": prompts.SOLVE_SYSTEM.format(course=question["course"])},
        {"role": "user", "content": prompts.with_figures(text, [images.file_url(file) for file in [*figures, *files]])},
    ]


def cut_off(session: Session, agent: str) -> bool:
    """Whether the agent's last request was cut off at the time limit, so that its answer may be unfinished."""
    requests = [request for request in session.trace if request["agent"] == agent]
    return bool(requests) and requests[-1]["finish_reason"] == "time"


def usable(session: Session, answer: Answer) -> bool:
    """Whether an agent's answer can be handed in: it has text, its last request was not cut off at the time limit, and
    its text did not degenerate into repetition."""
    text = strip_thinking(answer.text)
    return bool(text.strip()) and not cut_off(session, answer.by) and repetition_start(text) is None


def written(answer: Answer) -> bool:
    """Whether an agent's answer has any text besides its reasoning, usable or not. A strategy that falls back on an
    earlier answer when the last one cannot be used never falls back on one without text when the last one has some,
    since a cut-off answer is graded on what it contains, as in the bare strategy."""
    return bool(strip_thinking(answer.text).strip())


def candidate_text(session: Session, answer: Answer) -> str:
    """A candidate's text as another agent reads it: without its reasoning and without the repetition it degenerated
    into, which would only spend the reader's budget, and marked when it is empty, degenerate or unfinished."""
    text, repeated = _without_repetition(strip_thinking(answer.text))
    if not text.strip():
        return ("(empty: it degenerated into repetition before writing anything usable)" if repeated
                else "(empty: it was cut off before anything was written)")
    if repeated:
        return text + "\n\n(The answer degenerated into repeating itself here; the repetition is left out.)"
    if cut_off(session, answer.by):
        return text + "\n\n(The answer was cut off here at the time limit, unfinished.)"
    return text
