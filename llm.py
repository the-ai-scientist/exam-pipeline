"""Connection to an OpenAI-compatible server (Swiss AI on CSCS, or Ollama on this Mac), with a fake backend for tests.

The real backend reads API_BASE_URL and SWISSAI_RESEARCH_API_KEY from a .env file, by default
~/dslab-private/.env. The key may be left out for a server on localhost, which ignores it.
The fake backend returns canned replies, so the whole pipeline can be tested without a key or
network access.
"""

import json
import queue
import sys
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, NotRequired, TypedDict
from urllib.parse import urlparse

DEFAULT_ENV = Path.home() / "dslab-private" / ".env"
BASE_URL_VAR = "API_BASE_URL"
KEY_VAR = "SWISSAI_RESEARCH_API_KEY"
LOCAL_HOSTS = ("localhost", "127.0.0.1")
CSCS_PREFIX = "CSCS-Inference/"  # models run by CSCS itself
# The models that may receive official solutions, which grade sends: those run by CSCS and by EPFL's RCP
GRADER_PREFIXES = (CSCS_PREFIX, "RCP-AIaaS/")
RATE_LIMIT_ATTEMPTS = 5  # requests refused with "too many requests" are tried again after a wait, this many times

# A chat message such as {"role": "user", "content": "..."}, whose content may also be a list of parts (text and
# images). Typed Any: the openai library describes each kind of message with its own TypedDict, and plain dicts
# with the same keys work at run time but would not satisfy the type checker.
Message = Any


def is_cscs(model: str) -> bool:
    """True for a model run by CSCS itself."""
    return model.startswith(CSCS_PREFIX)


class IncompleteReply(Exception):
    """The stream ended without a finish reason: the server or the connection stopped the reply before the model
    was done, so its text is a fragment that must not be used. Callers treat it like any failed request."""


class ReplyInfo(TypedDict):
    """What LLM.chat returns next to the reply text."""
    usage: dict  # token counts as the server reports them; empty for the fake backend
    finish_reason: str | None  # "stop" when the model ended by itself, "length" when it hit max_tokens, "time"
    # when it was cut off at the time limit
    reasoning_chars: int  # length of the reasoning that some servers send separately from the reply
    reasoning: str  # that reasoning itself, also when the reply was cut off before the model wrote anything else
    seconds: float  # from the server accepting the request to the end of the reply, without any wait before it
    tool_calls: NotRequired[list[dict]]  # native tool calls, {"name", "arguments"}, which the text also renders
    stopped: NotRequired[bool]  # True when the caller's stop function ended the reply, as "stop" does


STOP_EVERY = 2000  # characters of a reply after which LLM.chat asks its stop function again

class LLM:
    def __init__(self, env_path: str | Path = DEFAULT_ENV, fake: bool = False, timeout: float | None = None) -> None:
        self.fake = fake
        self.local = False  # True for a server on localhost, such as Ollama on this Mac
        self.progress = True  # the progress line of each request; off when several requests run at the same time
        self.rate: RateLimit | None = None  # spaces the requests out when the server limits them per minute
        if fake:
            return
        from dotenv import dotenv_values
        from openai import OpenAI

        env_path = Path(env_path).expanduser()
        if not env_path.is_file():
            raise SystemExit(f"No .env file at {env_path}. Create it from env.example.")
        env = dotenv_values(env_path)
        base_url = env.get(BASE_URL_VAR)
        if not base_url:
            raise SystemExit(f"{BASE_URL_VAR} missing in {env_path}.")
        self.local = urlparse(base_url).hostname in LOCAL_HOSTS
        key = env.get(KEY_VAR)
        if not key:
            if not self.local:
                raise SystemExit(f"{KEY_VAR} missing in {env_path}.")
            key = "local"  # a local server such as Ollama ignores the key, but the client needs a string
        # seconds of silence before a request is given up; local models may need much longer
        if timeout is None:
            timeout = float(env.get("API_TIMEOUT_SECONDS") or 600)
        # No retries inside the openai library: they would bypass the rate limit (self.rate), and on a server that
        # counts refused requests too, retries sent faster than its limit keep every request refused.
        self.client = OpenAI(base_url=base_url, api_key=key, timeout=timeout, max_retries=0)

    def require_grader(self, model: str) -> None:
        """Exit unless the model may receive the official solutions, which grade sends: a model run by CSCS or by
        EPFL's RCP, a model served on localhost (such as Ollama on this Mac, though also anything tunnelled to
        localhost), or a fake one in the tests."""
        if not (model.startswith(GRADER_PREFIXES) or self.local or self.fake):
            sys.exit(f"{model} is run neither by CSCS nor by RCP. This step sends the official solutions, which only "
                     f"models whose names start with {' or '.join(GRADER_PREFIXES)} may receive.")

    def require_models(self, models: list[str]) -> None:
        """Exit before any request if a model is not on the server, so that a misspelt name does not make every
        request of a long run fail."""
        if self.fake:
            return
        available = set(self.list_models())
        missing = [model for model in models if model not in available]
        if missing:
            sys.exit(f"Not on the server: {', '.join(missing)}. The models command lists the models it has.")

    def list_models(self) -> list[str]:
        if self.fake:
            return ["fake/grader", "fake/solver-a", "fake/solver-b"]
        return sorted(model.id for model in self.client.models.list())

    def chat(self, model: str, messages: list[Message], task: str, meta: dict | None = None,
             temperature: float | None = None, max_tokens: int = 4096, thinking: bool = True,
             response_format: dict | None = None, time_limit: float | None = None,
             stop: Callable[[str], int | None] | None = None) -> tuple[str, ReplyInfo]:
        """Send one chat request and stream the reply, showing a progress line on the terminal.

        Returns the reply text and a dict with usage, finish reason and the length of any separate
        reasoning. With temperature=None none is sent, so the server applies the model's recommended
        sampling settings. thinking=False asks the server to switch off the model's reasoning, which
        works where its chat template supports `enable_thinking` (vLLM with GLM or Qwen, for example).
        response_format, such as a JSON schema, is passed on to the server, which then only lets the
        model write replies of that form. Streaming also makes the timeout apply to silence, not to the
        whole reply. A reply is complete only if it ends with finish reason "stop", or "length" at max_tokens.
        With time_limit, a reply still running after that many seconds is cut off there and kept, with finish
        reason "time", as at max_tokens; so is a stream that stops without a finish reason after time_limit, since
        that is how a server that ends every request after a fixed time (CSCS: ten minutes) stops it. The limit holds
        even while the server sends nothing, since the stream is read by a thread of its own.
        stop, given the reply so far, returns the length to keep once the reply should end there, or None; the
        reply is then cut there, the stream closed, and the finish reason is "stop", with info["stopped"]. It is
        asked when a piece of the reply holds a backtick and after every STOP_EVERY characters, which is all the
        sandbox needs (harnesses/agent.py): to end a reply after its code, and one that degenerates into repetition.
        Any other ending raises IncompleteReply: no finish reason at all, when the stream stopped in transit,
        or one such as "abort" or "error", which a server like vLLM sends when it stops a reply itself. Such
        a fragment would otherwise look complete.
        """
        if self.fake:
            return _fake_chat(model, messages, task, meta or {})
        options: dict = {} if temperature is None else {"temperature": temperature}
        if not thinking:
            options["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        if response_format:
            options["response_format"] = response_format
        stream = self._create(model=model, messages=messages, max_tokens=max_tokens,
                              stream=True, stream_options={"include_usage": True}, **options)
        start = time.monotonic()  # once the request was accepted, since a time limit on the server counts from there
        parts, reasoning, reasoning_chars, finish_reason, usage = [], [], 0, None, {}
        calls: dict[int, dict] = {}  # native tool calls by index, their arguments arriving in pieces
        progress = _Progress(self.progress)
        deadline = None if time_limit is None else start + time_limit
        stopped, done = False, threading.Event()  # done: the reader of the stream is to close it and end
        unchecked = 0  # characters of the reply received since stop was last asked
        try:
            for arrived, chunk in _chunks(stream, deadline, done):
                if chunk is None:  # the time limit passed while the server sent nothing
                    finish_reason = "time"
                    break
                if chunk.usage:  # sent in a last chunk without choices
                    usage = chunk.usage.model_dump()
                for choice in chunk.choices:
                    if choice.delta.content:
                        parts.append(choice.delta.content)
                        unchecked += len(choice.delta.content)
                        if stop and ("`" in choice.delta.content or unchecked >= STOP_EVERY):
                            unchecked = 0
                            keep = stop("".join(parts))
                            if keep is not None:
                                parts, finish_reason, stopped = ["".join(parts)[:keep]], "stop", True
                                break
                    extra = choice.delta.model_extra or {}
                    thought = extra.get("reasoning") or extra.get("reasoning_content") or ""
                    if thought:
                        reasoning.append(thought)
                        reasoning_chars += len(thought)
                    for call in getattr(choice.delta, "tool_calls", None) or []:
                        entry = calls.setdefault(call.index, {"name": "", "arguments": ""})
                        if call.function and call.function.name:
                            entry["name"] = call.function.name
                        if call.function and call.function.arguments:
                            entry["arguments"] += call.function.arguments
                    finish_reason = choice.finish_reason or finish_reason
                progress.show(reasoning_chars, sum(map(len, parts)))
                if stopped:
                    break
                if finish_reason is None and time_limit is not None and arrived - start >= time_limit:
                    finish_reason = "time"
                    break
        finally:
            done.set()  # so that the server stops writing, once the reader gets its next piece
            progress.clear()
        if finish_reason is None and time_limit is not None and time.monotonic() - start >= time_limit:
            finish_reason = "time"  # the server ended the request at its own time limit
        if finish_reason == "tool_calls":  # the model ended its turn with a tool call, as complete as "stop"
            finish_reason = "stop"
        if finish_reason not in ("stop", "length", "time"):
            tokens = usage.get("completion_tokens")
            raise IncompleteReply(
                f"the reply stopped after {time.monotonic() - start:.0f}s, with {reasoning_chars} characters of "
                f"reasoning and {sum(map(len, parts))} of answer, "
                + (f"finish reason {finish_reason!r}" if finish_reason else "no finish reason") + " and "
                + (f"{tokens} tokens counted by the server" if tokens is not None else "no token count")
                + " (the server or the connection stopped it before the model was done)")
        info: ReplyInfo = {"usage": usage, "finish_reason": finish_reason, "reasoning_chars": reasoning_chars,
                           "reasoning": "".join(reasoning), "seconds": time.monotonic() - start}
        if stopped:
            info["stopped"] = True
        if calls:
            info["tool_calls"] = list(calls.values())
            parts.append(_tool_calls_as_text(info["tool_calls"]))
        return "".join(parts), info

    def _create(self, **request: Any) -> Any:
        """Send a chat request, at most at the rate of self.rate. A request the server refuses because too many were
        sent (HTTP 429) is sent again after the wait the server asks for, or a minute, up to RATE_LIMIT_ATTEMPTS
        times, so that a long run is slowed down instead of losing answers. With a rate limit, the wait pauses all
        the requests of the command, since the server would refuse the others too."""
        from openai import RateLimitError  # imported here, like OpenAI in __init__, so that fake runs need no openai

        for attempt in range(1, RATE_LIMIT_ATTEMPTS + 1):
            if self.rate:
                self.rate.wait()
            try:
                return self.client.chat.completions.create(**request)
            except RateLimitError as error:
                if attempt == RATE_LIMIT_ATTEMPTS:
                    raise
                retry_after = error.response.headers.get("retry-after", "")
                delay = float(retry_after) if retry_after.replace(".", "", 1).isdigit() else 60
                print(f"  the server refused a request (too many per minute); waiting {delay:.0f}s", flush=True)
                if self.rate:
                    self.rate.pause(delay)  # the next self.rate.wait() of every thread waits as well
                else:
                    time.sleep(delay)


class RateLimit:
    """Requests spread evenly at per_minute per minute, shared by all the threads of a command. Even spacing rather
    than bursts matters on a server that counts every request of the last minute, refused ones included: a burst
    that goes over its limit gets refused and fills the next minute as well."""

    def __init__(self, per_minute: int) -> None:
        self.interval = 60 / per_minute  # seconds between two starts
        self.next = 0.0  # the earliest start of the next request (time.monotonic)
        self.lock = threading.Lock()

    def pause(self, seconds: float) -> None:
        """Let no request start in the next `seconds`, after the server refused one."""
        with self.lock:
            self.next = max(self.next, time.monotonic() + seconds)

    def wait(self) -> None:
        """Return at the time this request may start, and reserve that time."""
        with self.lock:
            start = max(time.monotonic(), self.next)
            self.next = start + self.interval
        time.sleep(max(0.0, start - time.monotonic()))  # outside the lock, so that other threads can reserve


class _Progress:
    """One self-overwriting terminal line with counts only, so long requests visibly make progress."""

    def __init__(self, wanted: bool = True) -> None:
        self.enabled = wanted and sys.stderr.isatty()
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


def _tool_calls_as_text(calls: list[dict]) -> str:
    """Native tool calls written out as the text the harnesses read: a call whose arguments hold code, such as
    {"code": "..."}, becomes a ```python block, which harnesses/agent.py runs; any other call is shown as JSON. Some
    models make such calls on servers that parse them, although no tool was offered."""
    blocks = []
    for call in calls:
        try:
            arguments = json.loads(call["arguments"] or "{}")
        except ValueError:
            arguments = call["arguments"]
        values = list(arguments.values()) if isinstance(arguments, dict) else []
        strings = [value for value in values if isinstance(value, str)]
        code = arguments.get("code") if isinstance(arguments, dict) else None
        code = code if isinstance(code, str) else strings[0] if len(strings) == 1 else None
        blocks.append(f"```python\n{code}\n```" if code is not None
                      else "```json\n" + json.dumps({"tool": call["name"], "arguments": arguments}) + "\n```")
    return "\n\n" + "\n\n".join(blocks)


FAKE_SLOW = "fake/slow"  # a fake model under test that is cut off at the time limit until it is handed its reasoning


def _fake_chat(model: str, messages: list[Message], task: str, meta: dict) -> tuple[str, ReplyInfo]:
    """The fake backend's reply and its info. FAKE_SLOW reasons until the time limit and writes nothing, unless its
    messages hand over its earlier reasoning (a continuation, prompts.continue_text): then it answers."""
    # imported here, so that llm.py loads without the rest of the pipeline
    from prompts import HANDOVER_TAG

    def text(content: str | list[dict]) -> str:
        return content if isinstance(content, str) else " ".join(part.get("text", "") for part in content)

    handed_over = any(f"<{HANDOVER_TAG}>" in text(message["content"]) for message in messages)
    if model == FAKE_SLOW and task == "solve" and not handed_over:
        reasoning = f"Scratch work on item {meta['item_id']}, not finished."
        return "", {"usage": {}, "finish_reason": "time", "reasoning_chars": len(reasoning), "reasoning": reasoning,
                    "seconds": 0.0}
    return _fake_reply(model, task, meta), {"usage": {}, "finish_reason": "stop", "reasoning_chars": 0,
                                            "reasoning": "", "seconds": 0.0}


def _fake_reply(model: str, task: str, meta: dict) -> str:
    if task == "vision":
        return " ".join(str(number) for number in meta["numbers"])
    if task == "solve":
        return f"<think>scratch work</think>Synthetic answer by {model} to item {meta['item_id']}."
    if task == "grade":
        # Full marks on every step except the last one, which gets its lowest allowed score.
        allowed = meta["allowed"]
        awarded = [max(scores) for scores in allowed[:-1]] + [min(allowed[-1])]
        return json.dumps({
            "steps": [{"index": n, "awarded": a, "reason": "synthetic"} for n, a in enumerate(awarded, 1)],
            "total": sum(awarded),
            "flag_for_review": False,
            "comment": "synthetic grade",
        })
    raise ValueError(f"unknown task: {task}")


_END = object()  # what the reading thread of _chunks queues after the last chunk


def _chunks(stream: Any, deadline: float | None, done: threading.Event) -> Iterator[tuple[float, Any]]:
    """The chunks of the stream, each with the time.monotonic() at which it arrived, then (now, None) if the deadline
    passes before the stream ends.

    A thread of its own reads the stream, so that a server that sends nothing for minutes cannot hold the request past
    its time limit, as the HTTP client's timeout, which applies to silence, would. An error of the stream is raised
    here. Once the caller sets done, the thread closes the stream at its next piece, so that the server stops
    writing, and ends; it also closes it at the end. Only this thread touches the stream: closing an HTTP stream from
    another thread while this one reads it can deadlock the client, and with it every later request."""
    pieces: queue.Queue = queue.Queue()

    def read() -> None:
        try:
            for chunk in stream:
                if done.is_set():
                    break
                pieces.put((time.monotonic(), chunk))
            pieces.put(_END)
        except BaseException as error:  # noqa: BLE001  raised again in the caller's thread
            pieces.put(error)
        finally:
            try:
                stream.close()
            except Exception:  # noqa: BLE001, S110  the server stops at its own limit
                pass

    threading.Thread(target=read, daemon=True).start()
    while True:
        try:
            piece = pieces.get(timeout=None if deadline is None else max(0.0, deadline - time.monotonic()))
        except queue.Empty:
            yield time.monotonic(), None
            return
        if piece is _END:
            return
        if isinstance(piece, BaseException):
            raise piece
        yield piece
