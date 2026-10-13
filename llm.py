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
from urllib.parse import urlparse

DEFAULT_ENV = Path.home() / "dslab-private" / ".env"
FIXTURES = Path(__file__).resolve().parent / "examples" / "synthetic_exam"
BASE_URL_VAR = "API_BASE_URL"
KEY_VAR = "SWISSAI_RESEARCH_API_KEY"
RENAMED = {  # names used until 11 October 2026
    "OPENAI_BASE_URL": BASE_URL_VAR, "OPENAI_API_KEY": KEY_VAR, "OPENAI_TIMEOUT_SECONDS": "API_TIMEOUT_SECONDS",
}
LOCAL_HOSTS = ("localhost", "127.0.0.1")


class LLM:
    def __init__(self, env_path=DEFAULT_ENV, fake=False):
        self.fake = fake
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
        key = env.get(KEY_VAR)
        if not key:
            if urlparse(base_url).hostname not in LOCAL_HOSTS:
                raise SystemExit(f"{KEY_VAR} missing in {env_path}.")
            key = "local"  # a local server such as Ollama ignores the key, but the client needs a string
        timeout = float(env.get("API_TIMEOUT_SECONDS") or 600)  # local models may need much longer
        self.client = OpenAI(base_url=base_url, api_key=key, timeout=timeout)

    def list_models(self):
        if self.fake:
            return ["fake/decomposer", "fake/grader", "fake/solver-a", "fake/solver-b"]
        return sorted(model.id for model in self.client.models.list())

    def chat(self, model, messages, task, meta=None, temperature=None, max_tokens=4096, thinking=True,
             response_format=None):
        """Send one chat request and stream the reply, showing a progress line on the terminal.

        Returns the reply text and a dict with usage, finish reason and the length of any separate
        reasoning. With temperature=None none is sent, so the server applies the model's recommended
        sampling settings. thinking=False asks the server to switch off the model's reasoning, which
        works where its chat template supports `enable_thinking` (vLLM with GLM or Qwen, for example).
        response_format, such as a JSON schema, is passed on to the server, which then only lets the
        model write replies of that form. Streaming also makes the timeout apply to silence, not to the
        whole reply.
        """
        if self.fake:
            return _fake_reply(model, task, meta or {}), {"usage": {}, "finish_reason": "stop", "reasoning_chars": 0}
        options = {} if temperature is None else {"temperature": temperature}
        if not thinking:
            options["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}
        if response_format:
            options["response_format"] = response_format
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
        return "".join(parts), {"usage": usage, "finish_reason": finish_reason, "reasoning_chars": reasoning_chars}

    def probe(self, model, interface, content, meta=None, response_format=None, max_tokens=2000):
        """One short request of the probe command, not streamed. interface "responses" uses the Responses
        interface (POST /responses), as the toolkit's scorer does; "chat" uses the chat interface, with
        reasoning switched off where the server supports it and an optional response_format (JSON schema).
        `content` is the list of parts of one user message. Returns the reply text; server errors are raised."""
        if self.fake:
            return _fake_reply(model, "probe", meta or {})
        message = [{"role": "user", "content": content}]
        if interface == "responses":
            return self.client.responses.create(model=model, input=message, max_output_tokens=max_tokens).output_text
        options = {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}}
        if response_format:
            options["response_format"] = response_format
        reply = self.client.chat.completions.create(model=model, messages=message, max_tokens=max_tokens, **options)
        return reply.choices[0].message.content or ""


class _Progress:
    """One self-overwriting terminal line with counts only, so long requests visibly make progress."""

    def __init__(self):
        self.enabled = sys.stderr.isatty()
        self.start = self.last = time.monotonic()

    def show(self, reasoning_chars, answer_chars):
        now = time.monotonic()
        if self.enabled and now - self.last >= 1:
            self.last = now
            sys.stderr.write(f"\r  {now - self.start:.0f}s: {reasoning_chars} characters of reasoning, "
                             f"{answer_chars} of answer received ")
            sys.stderr.flush()

    def clear(self):
        if self.enabled:
            sys.stderr.write("\r\033[K")  # back to the line start and erase it
            sys.stderr.flush()


def _fake_reply(model, task, meta):
    if task == "decompose":
        text = (FIXTURES / "items.txt").read_text(encoding="utf-8")
        if meta.get("exercise"):  # only that exercise's items, after notes, as real models sometimes write
            blocks = re.split(r"(?=^=== item )", text, flags=re.MULTILINE)[1:]
            pattern = rf"=== item {re.escape(meta['exercise'])}(?!\d)"
            text = "Notes written before the draft.\n" + "".join(b for b in blocks if re.match(pattern, b))
        # Wrapped in a code fence, as real models often do, to exercise the cleanup.
        return "```\n" + text + "```"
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
