"""What every strategy and modifier shares: their base classes, and the Session through which they reach the model.

The Session is what solve lends a strategy for one answer: every model call goes through Session.chat, which applies
the harness's modifiers to the request, holds the budget of the agent that sends it, and records each request, with
the model's reasoning, in the trace that the answer file keeps. Each agent of an answer, such as the proposer and the
corrector, has the budget of one bare answer, --max-tokens and --time-limit, across all of its requests, so that no
agent is cut off sooner than a bare answer would be and no request outlasts the server's own limit; an answer with
several agents can therefore cost several times a bare one, which its trace shows. The sandbox, when the harness has
one, belongs to the Session too, so every agent of the answer shares it, and so does the continuation, which continues
an agent's request cut off at the time limit with a budget of its own (continuation.py).

A Session can also resume an answer whose earlier attempt failed part way, such as a continuation the server ended:
solve saves the trace after every request (on_request), and a rerun hands it back as `replay`, so that the requests
that went through are not sent again (see Session.chat).
"""

from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple, NotRequired, TypedDict

from exam_items import Question
from harnesses.continuation import Continuation
from harnesses.rag import with_excerpts
from harnesses.sandbox import Run, Sandbox
from llm import LLM, Message, ReplyInfo


class Request(TypedDict):
    """One request of an answer, as the answer file's trace keeps it."""
    agent: str  # which agent of the strategy sent it, such as "answer", "proposer" or "judge"
    messages: list[Message]  # what was sent, with every image replaced by IMAGE_PLACEHOLDER
    reply: str
    reasoning: str  # the reasoning the server sent apart from the reply; empty if it sends none
    finish_reason: str | None
    usage: dict
    seconds: float
    started: NotRequired[str]  # when the request was made, before any wait for the rate limit; UTC, ISO 8601
    ended: NotRequired[str]  # when its reply was complete; the gaps between requests show any other wait
    stopped: NotRequired[bool]  # True when the reply was ended early: after its code, or where it degenerated
    degenerate: NotRequired[bool]  # True when the reply degenerated into repetition, which was cut off (agent.py)
    error: NotRequired[str]  # why a closing request failed; such an entry has no reply
    continuation: NotRequired[int]  # the number of the continuation this request was, 1 for the first (continuation.py)
    replayed: NotRequired[bool]  # True when the request was taken from an earlier attempt at the answer, not sent again


class Answer(NamedTuple):
    """What a strategy hands in: the text the grader reads, the sandbox files it cites as its figures, and the agent
    that wrote it."""
    text: str
    figures: list[str]  # file names in the sandbox's working folder; always empty without the sandbox
    by: str = "answer"  # such as "corrector", or "proposer" when the corrector's answer could not be used


IMAGE_PLACEHOLDER = "(image)"  # stands for an image in the trace, which would otherwise hold the whole file
DEFAULT_AGENT = Answer._field_defaults["by"]


class BudgetSpent(Exception):
    """The agent's tokens or time are used up, so Session.chat sends no further request for it. A strategy catches it
    and hands in what it has; otherwise solve counts the answer as failed."""


class Modifier:
    """A change to every request of an answer, whatever the strategy that sends it: Session.chat applies it to the
    messages before sending them. Subclasses set name and version and implement apply()."""
    name = ""
    version = ""

    def apply(self, messages: list[Message]) -> list[Message]:
        """The messages to send instead; a new list, since the strategy may send the same messages again."""
        raise NotImplementedError


class Session:
    """The budgets and the record of one answer. Time counts from the moment the server accepts a request, as in
    LLM.chat, so waiting for the rate limit does not count against the model, and neither does running code."""

    def __init__(self, llm: LLM, model: str, item_id: str, temperature: float | None, max_tokens: int,
                 time_limit: float | None, modifiers: Sequence[Modifier] = (), sandbox: Sandbox | None = None,
                 continuation: Continuation | None = None, replay: list[Request] | None = None,
                 excerpts: str | None = None) -> None:
        self.llm, self.model, self.item_id, self.temperature = llm, model, item_id, temperature
        self.max_tokens, self.time_limit, self.modifiers, self.sandbox = max_tokens, time_limit, modifiers, sandbox
        self.continuation = continuation
        self.excerpts = excerpts  # the part's excerpts of course material (rag.py), added to every request
        self.replay: list[Request] = list(replay or [])  # requests of an earlier attempt, in the order they were sent
        self.on_request: Callable[[], None] | None = None  # called after each request, such as to save the trace
        self.used: dict[str, list[float]] = defaultdict(lambda: [0, 0.0])  # agent: [tokens, seconds]
        self.trace: list[Request] = []
        self.code_runs: list[Run] = []

    @property
    def tokens(self) -> int:
        """Tokens used by all the agents of the answer, reasoning included."""
        return int(sum(tokens for tokens, _ in self.used.values()))

    @property
    def seconds(self) -> float:
        return sum(seconds for _, seconds in self.used.values())

    def remaining_tokens(self, agent: str = DEFAULT_AGENT) -> int:
        return self.max_tokens - int(self.used[agent][0])

    def remaining_seconds(self, agent: str = DEFAULT_AGENT) -> float | None:
        return None if self.time_limit is None else self.time_limit - self.used[agent][1]

    def budget(self) -> tuple[int, float | None]:
        """The budget of one bare answer, (--max-tokens, --time-limit), as an allowance for a request that comes on
        top of the agent's budget, such as a continuation."""
        return self.max_tokens, self.time_limit

    def chat(self, messages: list[Message], agent: str = DEFAULT_AGENT,
             allowance: tuple[int, float | None] | None = None, **options) -> tuple[str, ReplyInfo]:
        """Send one request of this agent, changed by the modifiers, with what is left of the agent's budget, and
        record it as sent. allowance, (tokens, seconds), gives the request that much instead, whatever the agent has
        left: the closing request of an agent with the sandbox (agent.py) or a continuation (continuation.py), which
        come on top of its budget and are counted with it. Options such as thinking=False go on to LLM.chat. Raises
        BudgetSpent when nothing is left, and what LLM.chat raises.

        When the next request of `replay` is this agent's with the same messages, it is not sent: its recorded reply
        is returned and counted as before, and the trace marks it as replayed. Once a request differs, the answer has
        gone another way than in the earlier attempt, and every request from there on is sent."""
        if allowance:
            tokens, seconds = allowance
        else:
            tokens, seconds = self.remaining_tokens(agent), self.remaining_seconds(agent)
            if tokens <= 0 or (seconds is not None and seconds <= 0):
                raise BudgetSpent(f"the {agent} has used {self.used[agent][0]:.0f} tokens and "
                                  f"{self.used[agent][1]:.0f}s")
        if self.excerpts:
            messages = with_excerpts(messages, self.excerpts)
        for modifier in self.modifiers:
            messages = modifier.apply(messages)
        recorded = self._replayed(agent, messages)
        if recorded:
            reply, info = recorded["reply"], _recorded_info(recorded)
            started, ended = recorded.get("started", ""), recorded.get("ended", "")
        else:
            started = _now()
            reply, info = self.llm.chat(self.model, messages, "solve", {"item_id": self.item_id},
                                        temperature=self.temperature, max_tokens=tokens, time_limit=seconds,
                                        **options)
            ended = _now()
        counted = info["usage"].get("completion_tokens")
        # A reply cut off has no token count, since the server sends it only at the end; one cut off at the token
        # limit used every token it was given, one cut off at the time limit leaves no time for another request, and
        # one ended after its code is counted at three characters a token, more than models write.
        if counted is None:
            counted = (tokens if info["finish_reason"] == "length"
                       else (len(reply) + len(info["reasoning"])) // 3 if info.get("stopped") else 0)
        self.used[agent][0] += counted
        self.used[agent][1] += info["seconds"]
        self.trace.append({"agent": agent, "messages": _without_images(messages), "reply": reply,
                           "reasoning": info["reasoning"], "finish_reason": info["finish_reason"],
                           "usage": info["usage"], "seconds": round(info["seconds"], 1), "started": started,
                           "ended": ended,
                           **({"stopped": True} if info.get("stopped") else {}),
                           **({"replayed": True} if recorded else {})})
        if self.on_request:
            self.on_request()
        return reply, info

    def _replayed(self, agent: str, messages: list[Message]) -> Request | None:
        """The next request of the earlier attempt if it is this one, the same agent with the same messages; None
        otherwise, and then nothing more is replayed."""
        if not self.replay:
            return None
        if self.replay[0]["agent"] == agent and self.replay[0]["messages"] == _without_images(messages):
            return self.replay.pop(0)
        self.replay = []
        return None

    def usage(self) -> dict:
        """The token counts of the whole answer: the server's own record when it made one request, the sums of the
        counts it gave otherwise."""
        if len(self.trace) == 1:
            return self.trace[0]["usage"]
        keys = ("prompt_tokens", "completion_tokens", "total_tokens")
        return {key: sum(request["usage"].get(key) or 0 for request in self.trace) for key in keys}

    def close(self) -> None:
        if self.sandbox:
            self.sandbox.close()


def _recorded_info(request: Request) -> ReplyInfo:
    """The ReplyInfo of a recorded request, as LLM.chat returned it."""
    info: ReplyInfo = {"usage": request["usage"], "finish_reason": request["finish_reason"],
                       "reasoning_chars": len(request["reasoning"]), "reasoning": request["reasoning"],
                       "seconds": request["seconds"]}
    if request.get("stopped"):
        info["stopped"] = True
    return info


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _without_images(messages: list[Message]) -> list[Message]:
    def part(content: dict) -> dict:
        return {"type": "image_url", "image_url": IMAGE_PLACEHOLDER} if content.get("type") == "image_url" else content

    return [{**message, "content": [part(c) for c in message["content"]]} if isinstance(message["content"], list)
            else message for message in messages]


class Strategy:
    """How a model answers one part: the requests it sends and how it turns their replies into one answer. Subclasses
    set name and version and implement answer()."""
    name = ""
    version = ""

    def answer(self, item_id: str, question: Question, figures: list[Path], session: Session) -> Answer:
        """The answer to one part; solve removes any <think> block from its text before it is graded. figures are the
        question's figure files to send, none without solve --images."""
        raise NotImplementedError
