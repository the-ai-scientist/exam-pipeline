"""One agent answering: the loop every strategy uses for each of its agents.

Without the sandbox, an agent sends one request and its reply is its answer, so the bare strategy sends exactly the
request of baseline v2. With the sandbox, the agent's system message gets prompts.TOOLS_NOTE, and every reply that ends
in ```python blocks without a "## Final answer" has its code run; the output, the errors and the images the code
saved go back to the model in the next message, until it writes its final answer, its budget is spent, or it has run
code MAX_RUNS times, after which it is asked for its final answer. The code is written as plain text rather than as
tool calls, which not every server enables, so the same loop works on every model.
"""

import re
from pathlib import Path

import images
import prompts
from common import strip_thinking
from exam_items import Question
from harnesses.base import Answer, BudgetSpent, Session
from llm import Message

MAX_RUNS = 8  # runs of code per agent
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
    messages = [{**messages[0], "content": messages[0]["content"] + "\n\n" + prompts.TOOLS_NOTE.format(runs=MAX_RUNS)},
                *messages[1:]]
    runs, text = 0, ""
    while True:
        try:
            reply, info = session.chat(messages, agent)
        except BudgetSpent:
            if not text:  # nothing written yet
                raise
            return final_answer(session, text, agent)  # the last reply, as far as it went
        text = strip_thinking(reply)
        code = CODE.findall(text)
        if FINAL in text or not code or info["finish_reason"] != "stop" or runs >= MAX_RUNS:
            return final_answer(session, text, agent)
        parts: list[str] = []
        urls: list[str] = []
        for piece in code:
            run = sandbox.run(piece, agent)
            session.code_runs.append(run)
            runs += 1
            output = run["stdout"][:MAX_OUTPUT] + ("\n[output cut]" if len(run["stdout"]) > MAX_OUTPUT else "")
            parts.append(f"Output:\n```\n{output}```" if output else "No output.")
            if run["error"]:
                parts.append(f"Error:\n```\n{run['error']}```")
            shown = [name for name in run["files"] if (path := sandbox.path(name))][:MAX_IMAGES]
            if shown:
                parts.append(f"Images saved: {', '.join(shown)}, shown above in this order.")
                urls += [images.file_url(sandbox.path(name)) for name in shown]  # type: ignore[arg-type]
        if runs >= MAX_RUNS:
            parts.append(f"You have run code {MAX_RUNS} times, the most allowed. Write your final answer now, "
                         f'after a line "{FINAL}".')
        messages = [*messages, {"role": "assistant", "content": text},
                    {"role": "user", "content": prompts.with_figures("\n\n".join(parts), urls)}]


def final_answer(session: Session, text: str, agent: str) -> Answer:
    """The part of a reply after its "## Final answer" line, or the whole reply without one, and the sandbox files it
    cites as [figure: <file>]."""
    if FINAL in text:
        text = text.split(FINAL, 1)[1].strip()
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
