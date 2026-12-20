"""Streaming chat clients for OpenAI-compatible model servers, plus an offline mock.

Providers (all speak the OpenAI chat-completions protocol):

    ollama     local models on your machine, free, no key          (default)
    gemini     Google Gemini through its OpenAI-compatible endpoint (GEMINI_API_KEY)
    fireworks  Fireworks AI open models                             (FIREWORKS_API_KEY)
    custom     any other OpenAI-compatible server: LM Studio, vLLM, Groq, OpenRouter ...
               (PATCHRACE_BASE_URL, optional PATCHRACE_API_KEY)

A lane's model can name its provider: "gemini:gemini-2.5-flash", "ollama:qwen2.5-coder:7b".
A bare model name uses the default provider. Only the Python standard library is used.
"""
from __future__ import annotations

import json
import os
import random
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Provider:
    name: str
    label: str
    base_url: str
    key_envs: tuple = ()
    default_model: str = ""
    timeout: float = 180.0
    key_help: str = ""


PROVIDERS = {
    "ollama": Provider(
        "ollama", "Ollama (local)", "http://localhost:11434/v1",
        default_model="qwen2.5-coder:7b", timeout=900.0),
    "gemini": Provider(
        "gemini", "Gemini", "https://generativelanguage.googleapis.com/v1beta/openai",
        key_envs=("GEMINI_API_KEY", "GOOGLE_API_KEY"), default_model="gemini-2.5-flash",
        key_help="Create a free key in Google AI Studio and put it in .env as GEMINI_API_KEY=..."),
    "fireworks": Provider(
        "fireworks", "Fireworks AI", "https://api.fireworks.ai/inference/v1",
        key_envs=("FIREWORKS_API_KEY",), default_model="glm-latest",
        key_help="Put your Fireworks API key (it starts with fw_) in .env as FIREWORKS_API_KEY=fw_..."),
    "custom": Provider(
        "custom", "OpenAI-compatible server", "",
        key_envs=("PATCHRACE_API_KEY",), default_model="",
        key_help="Set PATCHRACE_BASE_URL (and PATCHRACE_API_KEY if the server needs one) in .env."),
}

PLACEHOLDER_KEYS = {"", "fw_your_key_here", "fw_...", "your_key_here", "your_gemini_key_here"}


class LLMError(Exception):
    pass


class FatalError(LLMError):
    """Every lane would hit the same wall (no key, server down, model missing): stop the race."""


class AuthError(FatalError):
    pass


class Stopped(Exception):
    """Raised when the race no longer needs this answer."""


@dataclass
class Completion:
    text: str = ""
    served_by: str = ""          # model that actually answered, as the server reports it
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


def split_spec(spec: str, default_provider: str) -> tuple[str, str]:
    """'gemini:gemini-2.5-flash' -> ('gemini', 'gemini-2.5-flash'); 'qwen2.5-coder:7b' -> (default, same).

    An empty model, or "auto" (a Fireworks routing name some older .env files still carry), means the
    provider's default model, except on Fireworks where "auto" is passed through.
    """
    spec = spec.strip()
    head, sep, rest = spec.partition(":")
    if sep and head in PROVIDERS:
        provider, model = head, rest
    elif spec in PROVIDERS:
        provider, model = spec, ""
    else:
        provider, model = default_provider, spec
    if not model or (model == "auto" and provider != "fireworks"):
        model = PROVIDERS[provider].default_model
    return provider, model


def _ollama_base(host: str) -> str:
    host = host if host.startswith("http") else "http://" + host
    host = host.rstrip("/")
    return host if host.endswith("/v1") else host + "/v1"


class OpenAICompatClient:
    def __init__(self, provider: str, api_key: str | None = None, base_url: str | None = None,
                 timeout: float | None = None):
        if provider not in PROVIDERS:
            raise LLMError(f"unknown provider {provider!r}; use one of {', '.join(PROVIDERS)}")
        p = PROVIDERS[provider]
        self.provider = p
        self.label = p.label
        env_base = None
        if provider == "ollama" and os.environ.get("OLLAMA_HOST"):
            env_base = _ollama_base(os.environ["OLLAMA_HOST"])
        elif provider == "custom":
            env_base = os.environ.get("PATCHRACE_BASE_URL")
        self.base_url = (base_url or env_base or p.base_url).rstrip("/")
        if not self.base_url:
            raise FatalError(f"No server address for {p.label}. {p.key_help}")
        if api_key is None:
            api_key = next((os.environ[k] for k in p.key_envs if os.environ.get(k)), "")
        if p.key_envs and provider != "custom" and api_key.strip() in PLACEHOLDER_KEYS:
            raise AuthError(f"No {p.label} API key yet. {p.key_help} "
                            "(Or use --provider ollama to run free local models, or --mock.)")
        self.api_key = api_key
        self.timeout = timeout or p.timeout

    def _request(self, body: dict):
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream",
                   "User-Agent": "patch-race/0.2"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.base_url + "/chat/completions",
                                     data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
        return urllib.request.urlopen(req, timeout=self.timeout)

    def _open(self, body: dict, model: str, should_stop: Callable[[], bool]):
        waits = [3, 8, 15]   # free tiers rate-limit bursts; back off instead of failing the lane
        while True:
            try:
                return self._request(body)
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:500]
                if e.code == 400 and "stream_options" in body:
                    body = {k: v for k, v in body.items() if k != "stream_options"}
                    continue
                if e.code in (401, 403):
                    raise AuthError(f"{self.label} rejected the API key (HTTP {e.code}). "
                                    f"{self.provider.key_help}") from None
                if e.code == 404 and self.provider.name == "ollama":
                    raise FatalError(f"Ollama doesn't have the model {model!r}. "
                                     f"Run `ollama pull {model}` and try again.") from None
                if e.code == 404:
                    raise FatalError(f"{self.label} doesn't know the model {model!r} (HTTP 404). "
                                     f"Pick another with --models.") from None
                if e.code in (429, 503) and waits and not should_stop():
                    time.sleep(waits.pop(0))
                    continue
                raise LLMError(f"{self.label} returned HTTP {e.code}: {detail}") from None
            except urllib.error.URLError as e:
                if self.provider.name == "ollama":
                    raise FatalError("Can't reach Ollama at " + self.base_url + ". Open the Ollama app "
                                     "(or run `ollama serve`) and try again.") from None
                raise LLMError(f"could not reach {self.label}: {e.reason}") from None

    def stream(self, messages, model: str, temperature: float, max_tokens: int,
               on_token: TokenCallback, should_stop: Callable[[], bool], tag: str = "") -> Completion:
        body = {"model": model, "messages": messages, "temperature": temperature,
                "max_tokens": max_tokens, "stream": True, "stream_options": {"include_usage": True}}
        start = time.perf_counter()
        resp = self._open(body, model, should_stop)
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
                if chunk.get("error"):
                    raise LLMError(f"{self.label} error: {str(chunk['error'])[:300]}")
                if chunk.get("model"):
                    out.served_by = chunk["model"]
                usage = chunk.get("usage")
                if usage:
                    out.prompt_tokens = usage.get("prompt_tokens", 0) or 0
                    out.completion_tokens = usage.get("completion_tokens", 0) or 0
                for choice in chunk.get("choices") or []:
                    delta = choice.get("delta") or {}
                    piece = delta.get("content") or ""
                    thinking = delta.get("reasoning_content") or delta.get("reasoning") or ""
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
        out.served_by = out.served_by or model
        if not out.completion_tokens:
            out.completion_tokens = estimate_tokens(chars)
            out.tokens_estimated = True
        return out


class OllamaClient:
    """Ollama's native chat API. Unlike its OpenAI-compatible endpoint, it lets us set the context
    window (num_ctx). Ollama's default window is small, and a prompt that doesn't fit is cut from
    the front without any error, which silently drops the instructions."""

    def __init__(self, host: str | None = None, timeout: float | None = None):
        p = PROVIDERS["ollama"]
        self.provider = p
        self.label = p.label
        host = host or os.environ.get("OLLAMA_HOST") or "http://localhost:11434"
        host = host if host.startswith("http") else "http://" + host
        host = host.rstrip("/")
        self.base_url = host[:-3] if host.endswith("/v1") else host
        self.timeout = timeout or p.timeout
        self.num_ctx = int(os.environ.get("PATCHRACE_NUM_CTX", "8192"))
        self.keep_alive = os.environ.get("PATCHRACE_KEEP_ALIVE", "30m")

    def stream(self, messages, model: str, temperature: float, max_tokens: int,
               on_token: TokenCallback, should_stop: Callable[[], bool], tag: str = "") -> Completion:
        body = {"model": model, "messages": messages, "stream": True, "keep_alive": self.keep_alive,
                "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": self.num_ctx}}
        req = urllib.request.Request(self.base_url + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json",
                                              "User-Agent": "patch-race/0.3"}, method="POST")
        start = time.perf_counter()
        try:
            resp = urllib.request.urlopen(req, timeout=self.timeout)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if e.code == 404:
                raise FatalError(f"Ollama doesn't have the model {model!r}. "
                                 f"Run `ollama pull {model}` and try again.") from None
            raise LLMError(f"Ollama returned HTTP {e.code}: {detail}") from None
        except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
            raise FatalError(f"Can't reach Ollama at {self.base_url} ({getattr(e, 'reason', e)}). Open the "
                             "Ollama app (or run `ollama serve`), or check your ssh tunnel, and try again.") from None
        out = Completion(served_by=model)
        chars = 0
        with resp:
            for raw in resp:
                if should_stop():
                    raise Stopped()
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    chunk = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if chunk.get("error"):
                    raise LLMError(f"Ollama error: {str(chunk['error'])[:300]}")
                msg = chunk.get("message") or {}
                piece = msg.get("content") or ""
                thinking = msg.get("thinking") or ""
                if piece or thinking:
                    if not out.first_token_s:
                        out.first_token_s = time.perf_counter() - start
                    chars += len(piece) + len(thinking)
                    out.text += piece
                    on_token(piece or thinking, estimate_tokens(chars), time.perf_counter() - start)
                if chunk.get("done"):
                    out.prompt_tokens = chunk.get("prompt_eval_count", 0) or 0
                    out.completion_tokens = chunk.get("eval_count", 0) or 0
                    if out.prompt_tokens >= self.num_ctx - 16:
                        raise LLMError(f"the prompt filled Ollama's whole context window ({self.num_ctx} "
                                       "tokens); set PATCHRACE_NUM_CTX higher or use a narrower test command")
                    break
        out.seconds = time.perf_counter() - start
        if not out.completion_tokens:
            out.completion_tokens = estimate_tokens(chars)
            out.tokens_estimated = True
        return out


class Router:
    """Sends each lane to the provider its model spec names, creating clients on first use."""

    def __init__(self, default_provider: str = "ollama"):
        if default_provider not in PROVIDERS:
            raise LLMError(f"unknown provider {default_provider!r}; use one of {', '.join(PROVIDERS)}")
        self.default_provider = default_provider
        self.clients: dict = {}
        self.used: list = []

    @property
    def label(self) -> str:
        names = self.used or [self.default_provider]
        return " + ".join(PROVIDERS[n].label for n in names)

    def client(self, provider: str):
        if provider not in self.clients:
            self.clients[provider] = OllamaClient() if provider == "ollama" else OpenAICompatClient(provider)
            if provider not in self.used:
                self.used.append(provider)
        return self.clients[provider]

    def prepare(self, specs) -> None:
        """Create every client up front so a missing key fails before the race starts."""
        for spec in specs:
            self.client(split_spec(spec, self.default_provider)[0])

    def stream(self, messages, model, temperature, max_tokens, on_token, should_stop, tag=""):
        provider, name = split_spec(model, self.default_provider)
        comp = self.client(provider).stream(messages, name, temperature, max_tokens,
                                            on_token, should_stop, tag=tag)
        if provider != self.default_provider and not comp.served_by.startswith(provider + ":"):
            comp.served_by = f"{provider}:{comp.served_by}"
        return comp


@dataclass
class MockClient:
    """Plays back canned answers so the UI and the sandbox can be tried without any model.

    Every number it reports is labelled as simulated in the UI and the CLI.
    """
    answers: dict = field(default_factory=dict)   # strategy key -> list of answers (one per round)
    tokens_per_s: tuple = (650, 1100)
    label: str = "MOCK (no model calls)"

    def prepare(self, specs) -> None:
        pass

    def stream(self, messages, model, temperature, max_tokens, on_token, should_stop, tag="") -> Completion:
        strategy = tag
        # retries carry only the last attempt, so count rounds per lane: a 2-message prompt is round 1
        key = (strategy, id(threading.current_thread()))
        self._rounds = getattr(self, "_rounds", {})
        self._rounds[key] = 0 if len(messages) <= 2 else self._rounds.get(key, 0) + 1
        round_no = self._rounds[key]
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
