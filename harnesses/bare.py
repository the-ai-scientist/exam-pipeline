"""The bare strategy: one agent answering the question, as in baseline v2. Without the sandbox and modifiers it sends
exactly the request of v2, so it gives the answers v2 gave."""

from pathlib import Path

from common import BARE_HARNESS
from exam_items import Question
from harnesses.agent import question_messages, respond
from harnesses.base import Answer, Session, Strategy


class Bare(Strategy):
    """One agent: the exam's instructions, the problem's introduction and the question, with its figures first."""
    name = BARE_HARNESS
    version = "1"

    def answer(self, item_id: str, question: Question, figures: list[Path], session: Session) -> Answer:
        return respond(session, "answer", question_messages(item_id, question, figures))
