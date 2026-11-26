"""The correct strategy: a proposer answers, then a corrector checks the proposal and hands in the corrected answer.

Both agents are the model under test, each with the budget of one bare answer and, with the sandbox, the same sandbox,
so the corrector can rerun the proposer's code and see its plots. The corrector reads the proposal's text and figures,
not the proposer's reasoning. The proposal is handed in as it is when the corrector's answer cannot be used: its budget
spent before it wrote anything, its text empty, its last reply cut off at the time limit, or its text degenerated into
repetition, as a server that loses track of the reply makes it do. A cut-off or degenerate correction would otherwise
replace a proposal that may well be right with one that cannot be. A proposal without any text is never handed in
instead of a correction that has some: the corrector then answered the question alone, and its answer, even cut off, is
graded on what it contains, as in the bare strategy (version 3; version 2 handed in the empty proposal).
"""

from pathlib import Path

import prompts
from exam_items import Question
from harnesses.agent import (
    candidate_text,
    question_messages,
    respond,
    review_messages,
    usable,
    written,
)
from harnesses.base import Answer, BudgetSpent, Session, Strategy


class Correct(Strategy):
    name = "correct"
    version = "3"

    def answer(self, item_id: str, question: Question, figures: list[Path], session: Session) -> Answer:
        proposal = respond(session, "proposer", question_messages(item_id, question, figures))
        request = prompts.CORRECT_REQUEST.format(candidate=candidate_text(session, proposal))
        messages = review_messages(item_id, question, figures, session, request, [("the candidate answer", proposal)])
        try:
            corrected = respond(session, "corrector", messages)
        except BudgetSpent:
            return proposal
        if usable(session, corrected) or (written(corrected) and not written(proposal)):
            return corrected
        return proposal
