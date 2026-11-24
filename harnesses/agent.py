"""One agent answering: the loop every strategy uses for each of its agents.

Without the sandbox, an agent sends one request and its reply is its answer, so the bare strategy sends exactly the
request of baseline v2. With the sandbox, the agent's system message gets prompts.TOOLS_NOTE, which names the
question's figures, and the first ```python block of each reply is run; the output, the errors and the images the code
saved go back to the model in the next message. A reply with "## Final answer" has every one of its blocks run, in
order, so that the figures it cites exist. The loop ends with such a reply or a reply without code. When a final
answer cites files that do not exist, the model is told once and may create them. The code is plain text rather than
tool calls, which not every server enables; LLM.chat writes a native tool call out as such a block, so both work.

The agent's code rounds get the budget of a bare answer, so tools buy no extra time. When it is spent, when a round is
cut off, when the model has run code MAX_RUNS times, or when its last reply was only code, one closing request
follows (prompts.CLOSING_REQUEST): with reasoning switched off, the list of the files its code saved, and CLOSING
tokens and seconds of its own on top of the budget, so that work already done is always handed in. Code in that reply
is not run.

The answer an agent hands in is everything it wrote, all its replies in order, as without the sandbox the whole reply
is: models write their work before "## Final answer" and often only a summary after it. Its code blocks are left out,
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
from harnesses.sandbox import MEMORY, PYTHON_VERSION, Run, Sandbox, libraries
from llm import Message

MAX_RUNS = 8  # runs of code per agent
CLOSING = (2000, 60.0)  # tokens and seconds of the closing request, on top of the agent's budget
MAX_IMAGES = 4  # images shown back after one run
MAX_OUTPUT = 6000  # characters of printed output shown back after one run
FINAL = "## Final answer"
CODE = re.compile(r"```python[^\n]*\n(.*?)```", re.DOTALL)
FIGURE = re.compile(r"\[figure:\s*([^\]\s]+)\s*\]")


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
        reply, _ = session.chat(messages, agent)
        return Answer(reply, [], agent)
    note = prompts.TOOLS_NOTE.format(python=PYTHON_VERSION, libraries=libraries(), output=MAX_OUTPUT, images=MAX_IMAGES,
                                     timeout=f"{sandbox.timeout:g}", memory=MEMORY, runs=MAX_RUNS,
                                     figures=_figures_sentence(sandbox))
    messages = [{**messages[0], "content": messages[0]["content"] + "\n\n" + note}, *messages[1:]]
    runs, written, warned = 0, [], False  # written: the agent's replies so far, without reasoning
    while True:
        try:
            reply, info = session.chat(messages, agent)
        except BudgetSpent:
            if not written and not session.trace:  # the agent never had a budget to begin with
                raise
            return _close(session, agent, messages, written)
        text = strip_thinking(reply)
        if text:
            written.append(text)
            messages = [*messages, {"role": "assistant", "content": text}]
        if info["finish_reason"] != "stop":  # cut off at the budget, maybe in the middle of a round
            return _close(session, agent, messages, written)
        code = CODE.findall(text)
        final = FINAL in text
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
            parts.append(f"Your answer cites {', '.join(missing)}, which do not exist. Create them with one code "
                         f'block and write your final answer again after "{FINAL}", or leave out the citations.')
        if runs >= MAX_RUNS:
            return _close(session, agent, messages, written)
        messages = [*messages, {"role": "user", "content": prompts.with_figures("\n\n".join(parts), urls)}]


def _close(session: Session, agent: str, messages: list[Message], written: list[str]) -> Answer:
    """The closing request: the conversation so far, then CLOSING_REQUEST with the files the code saved, with reasoning
    switched off and the CLOSING allowance. Its reply is added to what the agent wrote, and its code is not run; if it
    fails, the agent hands in what it wrote before."""
    sandbox = session.sandbox
    files = sandbox.saved() if sandbox else []
    saved = (f"Your code saved {', '.join(files)}; cite those you want graded as [figure: <file>.png]." if files
             else "Your code saved no figures.")
    request = {"role": "user", "content": prompts.CLOSING_REQUEST.format(saved=saved)}
    if messages[-1]["role"] == "user":  # two messages of the same role in a row would confuse some chat templates
        request = {"role": "user", "content": _merged(messages[-1]["content"], request["content"])}
        messages = messages[:-1]
    try:
        reply, _ = session.chat([*messages, request], agent, allowance=CLOSING, thinking=False)
    except Exception:  # noqa: BLE001  the answer so far is better than none
        reply = ""
    text = strip_thinking(reply)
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
    return (f"The question's figures are {', '.join(files)}. show_figure(\"{sandbox.figures[0]}\") draws one with a "
            "pixel grid and returns the matplotlib axes, so that you can draw on top of it in its pixel coordinates, "
            "with y pointing down; then save it with plt.savefig.")


def _feedback(sandbox: Sandbox, run: Run) -> tuple[list[str], list[str]]:
    """What a run sends back to the model: its output, its error and the images it saved, as text and image URLs."""
    output = run["stdout"][:MAX_OUTPUT] + ("\n[output cut]" if len(run["stdout"]) > MAX_OUTPUT else "")
    parts = [f"Output:\n```\n{output}```" if output else "No output."]
    if run["error"]:
        parts.append(f"Error:\n```\n{run['error']}```")
    shown = [name for name in run["files"] if sandbox.path(name)][:MAX_IMAGES]
    urls = [images.file_url(path) for name in shown if (path := sandbox.path(name))]
    if shown:
        parts.append(f"Images saved: {', '.join(shown)}, shown above in this order.")
    return parts, urls


def final_answer(session: Session, written: list[str], agent: str) -> Answer:
    """Everything the agent wrote, its replies in order without their code blocks, and the sandbox files it cites
    as [figure: <file>] that exist."""
    text = re.sub(r"\n{3,}", "\n\n", CODE.sub("", "\n\n".join(written))).strip()
    sandbox = session.sandbox
    cited = dict.fromkeys(FIGURE.findall(text))  # in order, each once
    return Answer(text, [name for name in cited if sandbox and sandbox.path(name)], agent)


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


def candidate_text(answer: Answer) -> str:
    """A candidate's text as another agent reads it: without its reasoning, and marked when it is empty."""
    return strip_thinking(answer.text) or "(empty: it was cut off before anything was written)"
