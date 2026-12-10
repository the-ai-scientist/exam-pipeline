"""The RAG part of a harness: excerpts of course material added to each part's question.

The excerpts are retrieved before any request by retrieval.py, which searches a corpus of course material (students'
summaries, aid sheets) for each part and writes them into a passages.json. solve --rag <passages.json> then gives
every request of every agent the excerpts of its part, before the question's text and after its figures: the
proposer and the corrector, a continuation and the sandbox's rounds alike, so that no agent sees less than a student
with the same summaries. The models never search themselves, so every run gives a part the same excerpts. The harness
is named after the retrieval (retrieval.py --name, such as rag-summaries), so that answers given with different
corpora or settings never share a folder, and its version records the corpus's fingerprint and the number of
excerpts. Excerpts are course material only; a corpus must never hold the solution of an exam it is used on
(rag-corpus/manifest.csv and the overlap check of 26 Nov 2026).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from llm import Message

VERSION = "1"  # of how the excerpts are presented; the retrieval has its own fingerprint and settings
INTRO = ("Excerpts from students' summaries of this course, found by searching them for this question. They may "
         "contain errors or not apply to this question; use what helps.")


@dataclass(frozen=True)
class Rag:
    """The excerpts of a passages.json, by part (exam_id/item_id)."""
    name: str
    fingerprint: str
    k: int
    parts: dict[str, list[dict]] = field(repr=False)

    @classmethod
    def load(cls, path: Path) -> Rag:
        data = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
        return cls(data["name"], data["fingerprint"], data["k"], data["parts"])

    @property
    def version(self) -> str:
        return f"{VERSION} (corpus {self.fingerprint}, {self.k} excerpts)"

    def missing(self, keys: list[str]) -> list[str]:
        """The parts among these that have no excerpts."""
        return [key for key in keys if not self.parts.get(key)]

    def text(self, key: str) -> str | None:
        """The excerpts of a part as the model reads them, or None if it has none."""
        passages = self.parts.get(key)
        if not passages:
            return None
        blocks = [f"[{n}] {Path(p['source']).name}, page {p['page']}:\n{p['text'].strip()}"
                  for n, p in enumerate(passages, 1)]
        return INTRO + "\n\n<excerpts>\n" + "\n\n".join(blocks) + "\n</excerpts>"


def with_excerpts(messages: list[Message], excerpts: str) -> list[Message]:
    """The messages with the excerpts at the start of the first user message's text, after its figures."""
    first = next((n for n, message in enumerate(messages) if message["role"] == "user"), None)
    if first is None:
        return messages
    content = messages[first]["content"]
    if isinstance(content, str):
        new = excerpts + "\n\n" + content
    else:
        texts = [n for n, part in enumerate(content) if part.get("type") == "text"]
        if texts:
            at = texts[0]
            new = [*content[:at], {**content[at], "text": excerpts + "\n\n" + content[at]["text"]}, *content[at + 1:]]
        else:
            new = [*content, {"type": "text", "text": excerpts}]
    return [*messages[:first], {**messages[first], "content": new}, *messages[first + 1:]]
