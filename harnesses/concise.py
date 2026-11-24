"""The concise modifier: prompts.CONCISE_NOTE at the end of the system message of every request, asking the model to
work efficiently and finish in time. In v2 most answers cut off at the time limit were still reasoning when it came,
and were left empty."""

import prompts
from harnesses.base import Modifier
from llm import Message


class Concise(Modifier):
    """asks the model to work efficiently and to finish within the time limit"""
    name = "concise"
    version = "1"

    def apply(self, messages: list[Message]) -> list[Message]:
        if messages and messages[0]["role"] == "system":
            return [{**messages[0], "content": messages[0]["content"] + "\n\n" + prompts.CONCISE_NOTE}, *messages[1:]]
        return [{"role": "system", "content": prompts.CONCISE_NOTE}, *messages]
