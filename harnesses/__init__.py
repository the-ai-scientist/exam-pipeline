"""Harnesses: how a model under test answers one part of an exam.

A harness combines one strategy with, optionally, the sandbox and the continuation, and with any of the modifiers. The
strategy is how the answer comes about: its agents, the requests they send and how their replies become one answer, one
strategy per file. The sandbox lets every agent run Python, shared by all the agents of one answer. The continuation
continues any agent's request cut off at the time limit, handing over the model's reasoning so far. A modifier changes
every request of every agent, whatever the strategy. All of them reach the model only through the Session (base.py), one per answer,
which holds each agent's budget and records every request and every run of code in the answer's trace. A harness sees
only what a student sees, the question and its figures: solve never passes it the solution, the rubric or the grading
notes.

    Strategies   bare.py      one agent, with the request of baseline v2
                 correct.py   a proposer, then a corrector who hands in the corrected answer
                 judge.py     three answerers, then a judge who picks the best answer, corrects it and hands it in
    Tools        sandbox/     Python with numpy, scipy, sympy and matplotlib, for calculations and drawings
    Cut-offs     continuation.py   a request cut off at the time limit continued with the model's reasoning (harness 1)
    Excerpts     rag.py       excerpts of course material retrieved for each part (retrieval.py), added to every request
    Modifiers    concise.py   prompts.CONCISE_NOTE in every request, asking the model to work efficiently and finish

agent.py holds the loop of one agent, which every strategy uses. A harness is named after its parts, such as bare,
bare+continue+concise or judge+sandbox+concise, and every answer records that name and the parts' versions; report never mixes
the answers of two harnesses. A new strategy or modifier is a new file here, added to STRATEGIES or MODIFIERS. Bump its
version whenever what it sends changes.
"""

from dataclasses import dataclass, field
from pathlib import Path

from exam_items import Question
from harnesses.bare import Bare
from harnesses.base import (
    IMAGE_PLACEHOLDER,
    Answer,
    BudgetSpent,
    Modifier,
    Request,
    Session,
    Strategy,
)
from harnesses.concise import Concise
from harnesses.continuation import Continuation
from harnesses.correct import Correct
from harnesses.judge import Judge
from harnesses.rag import Rag
from harnesses.sandbox import BACKENDS, DEFAULT_IMAGE, SANDBOX_VERSION, Sandbox
from llm import LLM

STRATEGIES: dict[str, type[Strategy]] = {strategy.name: strategy for strategy in (Bare, Correct, Judge)}
MODIFIERS: dict[str, type[Modifier]] = {modifier.name: modifier for modifier in (Concise,)}  # in the order applied
SANDBOX = "sandbox"  # the name of the tools in a harness's name


@dataclass
class Harness:
    """One strategy, the sandbox or none, the continuation or none, the excerpts of course material or none, and the
    modifiers applied to every one of its requests."""
    strategy: Strategy
    modifiers: list[Modifier]
    sandbox: str | None = None  # the sandbox's backend, one of BACKENDS, or None for no sandbox
    image: str = field(default=DEFAULT_IMAGE)  # the sandbox's Docker image or Apptainer file
    continuation: Continuation | None = None
    rag: Rag | None = None  # the excerpts of a passages.json (rag.py), named after its retrieval

    @property
    def name(self) -> str:
        tools = [SANDBOX] if self.sandbox else []
        continued = [self.continuation.name] if self.continuation else []
        excerpts = [self.rag.name] if self.rag else []
        return "+".join([self.strategy.name, *tools, *continued, *excerpts,
                         *(modifier.name for modifier in self.modifiers)])

    @property
    def version(self) -> str:
        parts = [(self.strategy.name, self.strategy.version)]
        parts += [(SANDBOX, SANDBOX_VERSION)] if self.sandbox else []
        parts += [(self.continuation.name, self.continuation.version)] if self.continuation else []
        parts += [(self.rag.name, self.rag.version)] if self.rag else []
        parts += [(modifier.name, modifier.version) for modifier in self.modifiers]
        return ", ".join(f"{name} {version}" for name, version in parts)

    def session(self, llm: LLM, model: str, item_id: str, temperature: float | None, max_tokens: int,
                time_limit: float | None, figures: list[Path], replay: list[Request] | None = None,
                exam_id: str = "") -> Session:
        """The Session of one answer, with a sandbox of its own holding the question's figures when the harness has
        one; close it once the answer is saved. replay holds the requests of an earlier attempt at the answer, which
        are not sent again (Session.chat); a harness with the sandbox is never resumed, since the sandbox's state
        cannot be replayed. With excerpts, the part's (exam_id/item_id) are added to every request."""
        sandbox = Sandbox(figures, self.sandbox, self.image) if self.sandbox else None
        excerpts = self.rag.text(f"{exam_id}/{item_id}") if self.rag else None
        return Session(llm, model, item_id, temperature, max_tokens, time_limit, self.modifiers, sandbox,
                       self.continuation, None if self.sandbox else replay, excerpts)

    def answer(self, item_id: str, question: Question, figures: list[Path], session: Session) -> Answer:
        return self.strategy.answer(item_id, question, figures, session)


def harness(strategy: str, modifiers: list[str], sandbox: str | None = None, image: str = DEFAULT_IMAGE,
            continuation: Continuation | None = None, rag: Rag | None = None) -> Harness:
    """The harness of this strategy, sandbox backend, continuation, excerpts and modifiers. The modifiers are applied,
    and named, in the order of MODIFIERS whatever order they were given in, so that one combination always has one
    name."""
    chosen = [MODIFIERS[name]() for name in MODIFIERS if name in modifiers]
    return Harness(STRATEGIES[strategy](), chosen, sandbox, image, continuation, rag)


__all__ = ["BACKENDS", "IMAGE_PLACEHOLDER", "MODIFIERS", "SANDBOX", "STRATEGIES", "Answer", "Bare", "BudgetSpent",
           "Concise", "Continuation", "Correct", "Harness", "Judge", "Modifier", "Rag", "Request", "Sandbox", "Session",
           "Strategy", "harness"]
