"""Streaming chat client for Fireworks Nexus (OpenAI-compatible API), plus an offline mock.

Only the Python standard library is used, so there is nothing to install.
"""
from __future__ import annotations

import json
import os
import random
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

DEFAULT_BASE_URL = "https://api.fireworks.ai/inference/v1"


class LLMError(Exception):
    pass


class AuthError(LLMError):
    """The key is missing or rejected. Retrying can't help, so the race stops at once."""


KEY_HELP = ("Put your Fireworks API key (it starts with fw_) in the .env file in the patch-race folder, "
            "on the line FIREWORKS_API_KEY=fw_..., then run `python3 -m patchrace check`.")


class Stopped(Exception):
    """Raised when the race no longer needs this answer."""


@dataclass
class Completion:
    text: str = ""
    served_by: str = ""          # model that actually answered (Nexus Auto reports it)
    prompt_tokens: int = 0
    completion_tokens: int = 0   # includes reasoning tokens when the model reports them
    tokens_estimated: bool = False
    first_token_s: float = 0.0
    seconds: float = 0.0
    reasoning_chars: int = 0

    @property
    def tokens_per_s(self) -> float:
        gen = self.seconds - self.first_token_s
        return self.completion_tokens / gen if gen > 0.05 else 0.0


TokenCallback = Callable[[str, int, float], None]   # (text piece, tokens so far, elapsed seconds)


def estimate_tokens(chars: int) -> int:
    return max(1, round(chars / 3.8))


class FireworksClient:
    def __init__(self, api_key: str, base_url: str | None = None, timeout: float = 180.0):
        if not api_key or api_key.strip() in {"fw_your_key_here", "fw_..."}:
            raise AuthError("No Fireworks API key yet. " + KEY_HELP + " (Or add --mock to try it without a key.)")
        self.api_key = api_key
        self.base_url = (base_url or os.environ.get("FIREWORKS_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")
        self.timeout = timeout
        self.label = "Fireworks Nexus"

    def _request(self, body: dict):
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "User-Agent": "patch-race/0.1",
            },
            method="POST",
        )
        return urllib.request.urlopen(req, timeout=self.timeout)

    def stream(self, messages, model: str, temperature: float, max_tokens: int,
               on_token: TokenCallback, should_stop: Callable[[], bool], tag: str = "") -> Completion:
        body = {
            "model": model, "messages": messages, "temperature": temperature,
            "max_tokens": max_tokens, "stream": True,
            "stream_options": {"include_usage": True},
        }
        start = time.perf_counter()
        try:
            resp = self._request(body)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:500]
            if e.code == 400 and "stream_options" in detail:
                body.pop("stream_options")
                resp = self._request(body)
            elif e.code in (401, 403):
                raise AuthError(f"Fireworks rejected the API key (HTTP {e.code}). " + KEY_HELP) from None
            else:
                raise LLMError(f"Fireworks returned HTTP {e.code}: {detail}") from None
        except urllib.error.URLError as e:
            raise LLMError(f"could not reach Fireworks: {e.reason}") from None

        out = Completion()
        chars = 0
        with resp:
            for raw in resp:
                if should_stop():
                    raise Stopped()
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if chunk.get("model"):
                    out.served_by = chunk["model"]
                usage = chunk.get("usage")
                if usage:
                    out.prompt_tokens = usage.get("prompt_tokens", 0) or 0
                    out.completion_tokens = usage.get("completion_tokens", 0) or 0
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    piece = delta.get("content") or ""
                    thinking = delta.get("reasoning_content") or ""
                    if not (piece or thinking):
                        continue
                    if not out.first_token_s:
                        out.first_token_s = time.perf_counter() - start
                    chars += len(piece) + len(thinking)
                    out.reasoning_chars += len(thinking)
                    out.text += piece
                    # reasoning text is shown live too, so a thinking model never looks frozen
                    on_token(piece or thinking, estimate_tokens(chars), time.perf_counter() - start)
        out.seconds = time.perf_counter() - start
        if not out.completion_tokens:
            out.completion_tokens = estimate_tokens(chars)
            out.tokens_estimated = True
        return out


@dataclass
class MockClient:
    """Plays back canned answers so the UI and the sandbox can be tried without a key.

    Every number it reports is labelled as simulated in the UI and the CLI.
    """
    answers: dict = field(default_factory=dict)   # strategy key -> list of answers (one per round)
    tokens_per_s: tuple = (650, 1100)
    label: str = "MOCK (no model calls)"

    def stream(self, messages, model, temperature, max_tokens, on_token, should_stop, tag="") -> Completion:
        strategy = tag
        round_no = sum(1 for m in messages if m["role"] == "user") - 1
        options = self.answers.get(strategy) or ["I could not find a fix."]
        text = options[min(round_no, len(options) - 1)]
        rate = random.uniform(*self.tokens_per_s)
        start = time.perf_counter()
        time.sleep(random.uniform(0.15, 0.35))
        first = time.perf_counter() - start
        out = Completion(served_by="mock-model", first_token_s=first)
        sent = 0
        while sent < len(text):
            if should_stop():
                raise Stopped()
            n = random.randint(3, 9)
            piece = text[sent:sent + n]
            sent += n
            out.text += piece
            time.sleep(estimate_tokens(len(piece)) / rate)
            on_token(piece, estimate_tokens(sent), time.perf_counter() - start)
        out.completion_tokens = estimate_tokens(len(text))
        out.prompt_tokens = estimate_tokens(sum(len(m["content"]) for m in messages))
        out.tokens_estimated = True
        out.seconds = time.perf_counter() - start
        return out
