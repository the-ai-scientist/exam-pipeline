"""The judge strategy: several agents answer independently, then a judge picks the best answer, corrects it and hands
it in.

All agents are the model under test, each with the budget of one bare answer and, with the sandbox, the same sandbox,
so the judge can check a result by running code again. The answerers work one after the other, which keeps the
requests of one answer within the rate limit that the other answers share. The judge reads the answers' texts and
figures, not their reasoning. If the judge's answer cannot be used, nothing written, cut off at the time limit or
degenerated into repetition, the first usable answer is handed in, or else the first with any text. When no answer has
any text, the judge's is handed in as written, even cut off, since it is graded on what it contains, as in the bare
strategy (version 3; version 2 handed in an empty answer).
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


class Judge(Strategy):
    name = "judge"
    version = "3"
    answerers = 3

    def answer(self, item_id: str, question: Question, figures: list[Path], session: Session) -> Answer:
        base = question_messages(item_id, question, figures)
        answers = [respond(session, f"answerer {n}", base) for n in range(1, self.answerers + 1)]
        candidates = [(f"candidate {n}", answer) for n, answer in enumerate(answers, 1)]
        blocks = "\n\n".join(f"Candidate {n}:\n<candidate>\n{candidate_text(session, answer)}\n</candidate>"
                             for n, answer in enumerate(answers, 1))
        request = prompts.JUDGE_REQUEST.format(count=len(answers), candidates=blocks)
        fallback = next((answer for answer in answers if usable(session, answer)),
                        next((answer for answer in answers if answer.text.strip()), answers[0]))
        try:
            judged = respond(session, "judge", review_messages(item_id, question, figures, session, request,
                                                                 candidates))
        except BudgetSpent:
            return fallback
        if usable(session, judged) or (written(judged) and not written(fallback)):
            return judged
        return fallback
