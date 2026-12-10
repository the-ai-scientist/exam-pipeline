"""The continuation (harness 1): an agent's request cut off at the time limit is continued in a new request that hands
over the model's own reasoning so far.

The time limit comes from the servers (CSCS ends a request after ten or five minutes and keeps nothing), and how long a
model needs depends on how busy its server is, so a reply still reasoning when the limit comes is often left empty. The
continuation sends the agent's request again, with prompts.continue_text added to the text of its last user message:
the reasoning of the cut-off request, the start of the answer if it had begun one, and what to do next. Mode conclude
asks for the final answer at once with thinking switched off; mode think lets the model reason on first. The reasoning
goes into the user message rather than into an earlier assistant turn, since the chat templates of reasoning models
drop the reasoning of earlier turns. Each continuation gets a budget of its own, that of a bare answer (--max-tokens and
--time-limit), on top of the agent's: with less, a model that writes its working into the answer is cut off again while
it writes (300 seconds cut off 8 of Kimi's 12 continued answers in the pilot of 11 November). Its reply replaces the
cut-off one. Only the time limit starts a continuation, since continuing an answer cut off at the token limit would only
raise the token budget.

Without the sandbox, agent.respond continues the agent's request up to `count` times. With the sandbox, the agent's
closing request (agent._close) takes the handover and this budget instead of its small allowance, once; it always
concludes, since the closing request asks for the final answer. Measured as harness 1 in docs/results/continuation.md.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import prompts
from common import strip_thinking
from llm import Message, ReplyInfo

if TYPE_CHECKING:  # base.py imports this module, so the Session is only named here
    from harnesses.base import Session

NAME = "continue"
VERSION = "1"  # of the loop and how the handover is added; the prompt has its own, prompts.CONTINUE_PROMPT_VERSION


@dataclass(frozen=True)
class Continuation:
    """Up to `count` continuations of an agent's request cut off at the time limit, in mode think or conclude."""
    count: int = 1
    mode: str = "conclude"

    def __post_init__(self) -> None:
        if self.count < 1:
            raise ValueError(f"a continuation needs a count of at least 1, not {self.count}")
        if self.mode not in prompts.CONTINUE_MODES:
            raise ValueError(f"unknown continue mode {self.mode!r}; one of {', '.join(prompts.CONTINUE_MODES)}")

    @property
    def name(self) -> str:
        """continue for the setting of harness 1, one continuation in mode conclude; continue2, continue-think or
        continue2-think otherwise, so that answers given with different settings never share a folder."""
        return NAME + (str(self.count) if self.count != 1 else "") + (f"-{self.mode}" if self.mode != "conclude"
                                                                       else "")

    @property
    def version(self) -> str:
        return f"{VERSION} (prompt {prompts.CONTINUE_PROMPT_VERSION})"

    def messages(self, messages: list[Message], reasoning: str, answer: str) -> list[Message]:
        """The request of a continuation: the cut-off request's messages, with the handover added to the text of the
        last user message, after its figures."""
        handover = prompts.continue_text(reasoning, answer, self.mode)
        last = max(n for n, message in enumerate(messages) if message["role"] == "user")
        return [*messages[:last], {**messages[last], "content": appended(messages[last]["content"], handover)},
                *messages[last + 1:]]

    def run(self, session: Session, agent: str, messages: list[Message], reply: str,
            info: ReplyInfo) -> tuple[str, ReplyInfo]:
        """Continue the agent's request, sent as `messages`, while its reply was cut off at the time limit, up to
        `count` times; returns the last reply and its info. Each continuation is marked in the trace with its
        number."""
        for number in range(1, self.count + 1):
            if info["finish_reason"] != "time":
                break
            request = self.messages(messages, info["reasoning"], strip_thinking(reply))
            reply, info = session.chat(request, agent, allowance=session.budget(), thinking=self.mode == "think")
            session.trace[-1]["continuation"] = number
        return reply, info


def appended(content: str | list[dict], text: str) -> str | list[dict]:
    """A message's content with text added to the end of its last text part, as harness 1 added the handover to the
    question; a new text part if it has none."""
    if isinstance(content, str):
        return content + text
    texts = [n for n, part in enumerate(content) if part.get("type") == "text"]
    if not texts:
        return [*content, {"type": "text", "text": text.lstrip()}]
    last = texts[-1]
    return [*content[:last], {**content[last], "text": content[last]["text"] + text}, *content[last + 1:]]


def handover_reasoning(session: Session, agent: str) -> str | None:
    """The reasoning of the agent's last request if it was cut off at the time limit, for the sandbox's closing request;
    None if it was not cut off there."""
    requests = [request for request in session.trace if request["agent"] == agent]
    if not requests or requests[-1]["finish_reason"] != "time":
        return None
    return requests[-1]["reasoning"]
