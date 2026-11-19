"""The correct strategy: a proposer answers, then a corrector checks the proposal and hands in the corrected answer.

Both agents are the model under test, each with the budget of one bare answer and, with the sandbox, the same sandbox,
so the corrector can rerun the proposer's code and see its plots. The corrector reads the proposal's text and figures,
not the proposer's reasoning. If the corrector cannot write anything, its budget spent or its reply cut off before any
text, the proposal is handed in as it is.
"""

from pathlib import Path

import prompts
from exam_items import Question
from harnesses.agent import candidate_text, question_messages, respond, review_messages
from harnesses.base import Answer, BudgetSpent, Session, Strategy


class Correct(Strategy):
    name = "correct"
    version = "1"

    def answer(self, item_id: str, question: Question, figures: list[Path], session: Session) -> Answer:
        proposal = respond(session, "proposer", question_messages(item_id, question, figures))
        request = prompts.CORRECT_REQUEST.format(candidate=candidate_text(proposal))
        messages = review_messages(item_id, question, figures, session, request, [("the candidate answer", proposal)])
        try:
            corrected = respond(session, "corrector", messages)
        except BudgetSpent:
            return proposal
        return corrected if corrected.text.strip() else proposal
