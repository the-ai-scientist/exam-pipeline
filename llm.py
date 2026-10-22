"""Connection to an OpenAI-compatible server (Swiss AI on CSCS, or Ollama on this Mac), with a fake backend for tests.

The real backend reads API_BASE_URL and SWISSAI_RESEARCH_API_KEY from a .env file, by default
~/dslab-private/.env. The key may be left out for a server on localhost, which ignores it.
The fake backend returns canned replies built from the synthetic example, so the whole
pipeline can be tested without a key or network access.
"""

import json
import re
import sys
import time
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import urlparse

DEFAULT_ENV = Path.home() / "dslab-private" / ".env"
FIXTURES = Path(__file__).resolve().parent / "examples" / "synthetic_exam"
BASE_URL_VAR = "API_BASE_URL"
KEY_VAR = "SWISSAI_RESEARCH_API_KEY"
RENAMED = {  # names used until 11 October 2026
    "OPENAI_BASE_URL": BASE_URL_VAR, "OPENAI_API_KEY": KEY_VAR, "OPENAI_TIMEOUT_SECONDS": "API_TIMEOUT_SECONDS",
}
LOCAL_HOSTS = ("localhost", "127.0.0.1")
CSCS_PREFIX = "CSCS-Inference/"  # models run by CSCS itself, the only ones that may receive official solutions

# A chat message such as {"role": "user", "content": "..."}, whose content may also be a list of parts (text and
# images). Typed Any: the openai library describes each kind of message with its own TypedDict, and plain dicts
# with the same keys work at run time but would not satisfy the type checker.
Message = Any


class IncompleteReply(Exception):
    """The stream ended without a finish reason: the server or the connection stopped the reply before the model
    was done, so its text is a fragment that must not be used. Callers treat it like any failed request."""


class ReplyInfo(TypedDict):
    """What LLM.chat returns next to the reply text."""
    usage: dict  # token counts as the server reports them; empty for the fake backend
    finish_reason: str | None  # "stop" when the model ended by itself, "length" when it hit max_tokens
    reasoning_chars: int  # length of the reasoning that some servers send separately from the reply


class LLM:
    def __init__(self, env_path: str | Path = DEFAULT_ENV, fake: bool = False) -> None:
        self.fake = fake
        self.local = False  # True for a server on this Mac, such as Ollama
        if fake:
            return
        from dotenv import dotenv_values
        from openai import OpenAI

        env_path = Path(env_path).expanduser()
        if not env_path.is_file():
            raise SystemExit(f"No .env file at {env_path}. Create it from env.example.")
        env = dotenv_values(env_path)
        old = [f"{name} to {new}" for name, new in RENAMED.items() if name in env]
        if old:
            raise SystemExit(f"{env_path} uses old variable names. Rename {' and '.join(old)} (see env.example).")
        base_url = env.get(BASE_URL_VAR)
        if not base_url:
            raise SystemExit(f"{BASE_URL_VAR} missing in {env_path}.")
        self.local = urlparse(base_url).hostname in LOCAL_HOSTS
        key = env.get(KEY_VAR)
        if not key:
            if not self.local:
                raise SystemExit(f"{KEY_VAR} missing in {env_path}.")
            key = "local"  # a local server such as Ollama ignores the key, but the client needs a string
        timeout = float(env.get("API_TIMEOUT_SECONDS") or 600)  # local models may need much longer
        self.client = OpenAI(base_url=base_url, api_key=key, timeout=timeout)

    def require_cscs(self, model: str) -> None:
        """Exit unless the model may receive the official solutions, which outline, decompose and grade send: a
        model run by CSCS, a model on this Mac (Ollama), or a fake one in the tests."""
        if not (model.startswith(CSCS_PREFIX) or self.local or self.fake):
            sys.exit(f"{model} is not run by CSCS. This step sends the official solutions, which only models whose "
                     f"names start with {CSCS_PREFIX} may receive.")

    def list_models(self) -> list[str]:
        if self.fake:
            return ["fake/decomposer", "fake/grader", "fake/solver-a", "fake/solver-b"]
        return sorted(model.id for model in self.client.models.list())

    def chat(self, model: str, messages: list[Message], task: str, meta: dict | None = None,
             temperature: float | None = None, max_tokens: int = 4096, thinking: bool = True,
             response_format: dict | None = None) -> tuple[str, ReplyInfo]:
        """Send one chat request and stream the reply, showing a progress line on the terminal.

        Returns the reply text and a dict with usage, finish reason and the length of any separate
        reasoning. With temperature=None none is sent, so the server applies the model's recommended
        sampling settings. thinking=False asks the server to switch off the model's reasoning, which
        works where its chat template supports `enable_thinking` (vLLM with GLM or Qwen, for example).
        response_format, such as a JSON schema, is passed on to the server, which then only lets the
        model write replies of that form. Streaming also makes the timeout apply to silence, not to the
        whole reply. A reply is complete only if it ends with finish reason "stop", or "length" at max_tokens.
        Any other ending raises IncompleteReply: no finish reason at all, when the stream stopped in transit,
        or one such as "abort" or "error", which a server like vLLM sends when it stops a reply itself. Such
        a fragment would otherwise look complete.
        """
        if self.fake:
            return _fake_reply(model, task, meta or {}), {"usage": {}, "finish_reason": "stop", "reasoning_chars": 0}
        options: dict = {} if temperature is None else {"temperature": temperature}
        if not thinking:
            options["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        if response_format:
            options["response_format"] = response_format
        start = time.monotonic()  # before the request, since a time limit on the server counts from there
        stream = self.client.chat.completions.create(
            model=model, messages=messages, max_tokens=max_tokens,
            stream=True, stream_options={"include_usage": True}, **options,
        )
        parts, reasoning_chars, finish_reason, usage = [], 0, None, {}
        progress = _Progress()
        try:
            for chunk in stream:
                if chunk.usage:  # sent in a last chunk without choices
                    usage = chunk.usage.model_dump()
                for choice in chunk.choices:
                    if choice.delta.content:
                        parts.append(choice.delta.content)
                    extra = choice.delta.model_extra or {}
                    reasoning_chars += len(extra.get("reasoning") or extra.get("reasoning_content") or "")
                    finish_reason = choice.finish_reason or finish_reason
                progress.show(reasoning_chars, sum(map(len, parts)))
        finally:
            progress.clear()
        if finish_reason not in ("stop", "length"):
            tokens = usage.get("completion_tokens")
            raise IncompleteReply(
                f"the reply stopped after {time.monotonic() - start:.0f}s, with {reasoning_chars} characters of "
                f"reasoning and {sum(map(len, parts))} of answer, "
                + (f"finish reason {finish_reason!r}" if finish_reason else "no finish reason") + " and "
                + (f"{tokens} tokens counted by the server" if tokens is not None else "no token count")
                + " (the server or the connection stopped it before the model was done)")
        return "".join(parts), {"usage": usage, "finish_reason": finish_reason, "reasoning_chars": reasoning_chars}

    def probe(self, model: str, interface: str, content: list[dict], meta: dict | None = None,
              response_format: dict | None = None, max_tokens: int = 2000) -> str:
        """One short request of the probe command, not streamed. interface "responses" uses the Responses
        interface (POST /responses), as the toolkit's scorer does; "chat" uses the chat interface, with
        reasoning switched off where the server supports it and an optional response_format (JSON schema).
        `content` is the list of parts of one user message. Returns the reply text; server errors are raised."""
        if self.fake:
            return _fake_reply(model, "probe", meta or {})
        message: list[Message] = [{"role": "user", "content": content}]
        if interface == "responses":
            return self.client.responses.create(model=model, input=message, max_output_tokens=max_tokens).output_text
        options: dict = {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}}
        if response_format:
            options["response_format"] = response_format
        reply = self.client.chat.completions.create(model=model, messages=message, max_tokens=max_tokens, **options)
        return reply.choices[0].message.content or ""


class _Progress:
    """One self-overwriting terminal line with counts only, so long requests visibly make progress."""

    def __init__(self) -> None:
        self.enabled = sys.stderr.isatty()
        self.start = self.last = time.monotonic()

    def show(self, reasoning_chars: int, answer_chars: int) -> None:
        now = time.monotonic()
        if self.enabled and now - self.last >= 1:
            self.last = now
            sys.stderr.write(f"\r  {now - self.start:.0f}s: {reasoning_chars} characters of reasoning, "
                             f"{answer_chars} of answer received ")
            sys.stderr.flush()

    def clear(self) -> None:
        if self.enabled:
            sys.stderr.write("\r\033[K")  # back to the line start and erase it
            sys.stderr.flush()


def _fake_reply(model: str, task: str, meta: dict) -> str:
    if task == "outline":
        # The invented exam has problem 1 on page 1 and problem 2 on page 2. After reasoning and in a code fence,
        # as real models often write it, to exercise the cleanup.
        outline = {"total_points": 8, "exercises": [{"label": "1", "first_page": 1, "last_page": 1, "points": 5},
                                                    {"label": "2", "first_page": 2, "last_page": 2, "points": 3}]}
        return f"<think>The cover page states 8 points.</think>```json\n{json.dumps(outline)}\n```"
    if task == "decompose":
        # The requested exercise's items, after notes and in a code fence, as real models often write them,
        # to exercise the cleanup.
        text = (FIXTURES / "items.txt").read_text(encoding="utf-8")
        blocks = re.split(r"(?=^=== item )", text, flags=re.MULTILINE)[1:]
        pattern = rf"=== item {re.escape(meta['exercise'])}(?!\d)"
        return "```\nNotes written before the draft.\n" + "".join(b for b in blocks if re.match(pattern, b)) + "```"
    if task == "vision":
        return " ".join(str(number) for number in meta["numbers"])
    if task == "probe":
        return json.dumps({"number": meta["number"]}) if meta.get("json") else str(meta["number"])
    if task == "solve":
        return f"<think>scratch work</think>Synthetic answer by {model} to item {meta['item_id']}."
    if task == "grade":
        # Full marks on every step except the last one.
        maxima = meta["step_points"]
        awarded = maxima[:-1] + [0]
        return json.dumps({
            "steps": [{"index": n, "awarded": a, "reason": "synthetic"} for n, a in enumerate(awarded, 1)],
            "total": sum(awarded),
            "flag_for_review": False,
            "comment": "synthetic grade",
        })
    raise ValueError(f"unknown task: {task}")
