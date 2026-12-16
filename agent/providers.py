"""Model providers for the bounded agent: mock (interface tests), Ollama (local), Anthropic.

Every provider returns a Completion with the exact model identity it used and
the token counts the backend reported. The mock reports counts as estimates
and says so (token_count_method).
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union


class ProviderUnavailable(RuntimeError):
    """The backend could not be reached or refused the request (infrastructure, retryable)."""


class ProviderTimeout(TimeoutError):
    """The backend did not answer within the remaining time budget."""


class PromptTooLarge(ValueError):
    """The prompt plus the answer budget cannot fit the model's context window. The call is not made: a
    backend that silently truncates the prompt would drop the format instructions (not retryable)."""


# Conservative prompt-size estimate: measured 3.6-4.5 characters per token for qwen2.5-coder prompts with
# Solidity source (431 earlier prompts); dividing by 3 over-estimates the token count.
CHARS_PER_TOKEN_ESTIMATE = 3


def estimate_tokens(text: str) -> int:
    return -(-len(text) // CHARS_PER_TOKEN_ESTIMATE)


@dataclass
class Completion:
    text: str
    provider: str
    model_id: str
    model_version: Optional[str]
    prompt_tokens: int
    completion_tokens: int
    token_count_method: str
    wall_time_ms: int
    params: Dict[str, Any] = field(default_factory=dict)


class Provider:
    name = "base"
    context_tokens = None     # model context window in tokens, when the backend has a fixed one

    def identity(self) -> Dict[str, Any]:
        raise NotImplementedError

    def complete(self, system: str, user: str, *, max_tokens: int, timeout_s: float) -> Completion:
        raise NotImplementedError


Scripted = Union[str, Exception, Callable[[str, str], str]]


class MockProvider(Provider):
    """Replays scripted responses in order (strings, exceptions to raise, or callables)."""

    name = "mock"

    def __init__(self, responses: List[Scripted], model_id: str = "mock-scripted-v1", delay_s: float = 0.0):
        self.responses = list(responses)
        self.model_id = model_id
        self.delay_s = delay_s
        self.calls: List[Dict[str, str]] = []

    def identity(self) -> Dict[str, Any]:
        return {"provider": self.name, "model_id": self.model_id, "model_version": "scripted"}

    def complete(self, system: str, user: str, *, max_tokens: int, timeout_s: float) -> Completion:
        t0 = time.perf_counter()
        self.calls.append({"system": system, "user": user})
        if self.delay_s:
            if self.delay_s > timeout_s:
                time.sleep(max(timeout_s, 0))
                raise ProviderTimeout(f"mock delay {self.delay_s}s exceeds remaining {timeout_s:.1f}s")
            time.sleep(self.delay_s)
        if not self.responses:
            raise ProviderUnavailable("mock has no scripted response left")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        text = item(system, user) if callable(item) else item
        return Completion(text=text, provider=self.name, model_id=self.model_id, model_version="scripted",
                          prompt_tokens=len((system + user).split()), completion_tokens=len(text.split()),
                          token_count_method="mock-estimate-whitespace-words",
                          wall_time_ms=int((time.perf_counter() - t0) * 1000))


class OllamaProvider(Provider):
    name = "ollama"

    def __init__(self, model: Optional[str] = None, host: Optional[str] = None,
                 temperature: float = 0.2, seed: Optional[int] = 7):
        self.model = model or os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        self.temperature = temperature
        self.seed = seed
        self.num_ctx = int(os.environ.get("AMASCA_OLLAMA_NUM_CTX", "8192") or "8192")
        self._digest: Optional[str] = None

    @property
    def context_tokens(self) -> int:
        return self.num_ctx

    def _requests(self):
        import requests
        return requests

    def identity(self) -> Dict[str, Any]:
        if self._digest is None:
            rq = self._requests()
            try:
                tags = rq.get(f"{self.host}/api/tags", timeout=10).json()
            except Exception as exc:  # noqa: BLE001 - any transport error means unavailable
                raise ProviderUnavailable(f"ollama not reachable at {self.host}: {exc}") from exc
            for m in tags.get("models", []):
                if m.get("name") == self.model or m.get("model") == self.model:
                    self._digest = "sha256:" + m.get("digest", "")
                    break
            else:
                raise ProviderUnavailable(f"ollama model {self.model} is not pulled")
        return {"provider": self.name, "model_id": self.model, "model_version": self._digest}

    def complete(self, system: str, user: str, *, max_tokens: int, timeout_s: float) -> Completion:
        ident = self.identity()
        rq = self._requests()
        need = estimate_tokens(system) + estimate_tokens(user) + max_tokens
        if need > self.num_ctx:
            raise PromptTooLarge(f"prompt (estimated {need - max_tokens} tokens) + answer budget {max_tokens} "
                                 f"exceeds the model context num_ctx={self.num_ctx}")
        params = {"temperature": self.temperature, "num_predict": max_tokens, "num_ctx": self.num_ctx}
        if self.seed is not None:
            params["seed"] = self.seed
        body = {"model": self.model, "stream": False, "options": params,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        t0 = time.perf_counter()
        try:
            resp = rq.post(f"{self.host}/api/chat", json=body, timeout=max(timeout_s, 1))
        except rq.exceptions.Timeout as exc:
            raise ProviderTimeout(f"ollama gave no answer within {timeout_s:.0f}s") from exc
        except rq.exceptions.RequestException as exc:
            raise ProviderUnavailable(f"ollama request failed: {exc}") from exc
        if resp.status_code != 200:
            raise ProviderUnavailable(f"ollama HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        return Completion(text=data.get("message", {}).get("content", ""), provider=self.name,
                          model_id=self.model, model_version=ident["model_version"],
                          prompt_tokens=int(data.get("prompt_eval_count") or 0),
                          completion_tokens=int(data.get("eval_count") or 0),
                          token_count_method="backend-reported",
                          wall_time_ms=int((time.perf_counter() - t0) * 1000), params=params)


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model: Optional[str] = None):
        self.model = model or os.environ.get("ANTHROPIC_MODEL") or ""   # no default: name the model explicitly

    def identity(self) -> Dict[str, Any]:
        return {"provider": self.name, "model_id": self.model, "model_version": None}

    def complete(self, system: str, user: str, *, max_tokens: int, timeout_s: float) -> Completion:
        if not self.model:
            raise ProviderUnavailable("set --model or ANTHROPIC_MODEL for the anthropic provider")
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise ProviderUnavailable("ANTHROPIC_API_KEY is not set")
        try:
            import anthropic
        except ImportError as exc:
            raise ProviderUnavailable("the anthropic package is not installed") from exc
        client = anthropic.Anthropic(timeout=max(timeout_s, 1), max_retries=0)
        t0 = time.perf_counter()
        try:
            msg = client.messages.create(model=self.model, max_tokens=max_tokens, system=system,
                                         messages=[{"role": "user", "content": user}])
        except anthropic.APITimeoutError as exc:
            raise ProviderTimeout(str(exc)) from exc
        except anthropic.APIError as exc:
            raise ProviderUnavailable(str(exc)) from exc
        text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
        return Completion(text=text, provider=self.name, model_id=self.model, model_version=msg.model,
                          prompt_tokens=msg.usage.input_tokens, completion_tokens=msg.usage.output_tokens,
                          token_count_method="backend-reported",
                          wall_time_ms=int((time.perf_counter() - t0) * 1000), params={})


def make_provider(name: str, model: Optional[str] = None, seed: Optional[int] = None) -> Provider:
    """seed: Ollama sampling seed (recorded in each completion's params); None keeps the default 7."""
    if name == "ollama":
        return OllamaProvider(model) if seed is None else OllamaProvider(model, seed=seed)
    if name == "anthropic":
        return AnthropicProvider(model)
    raise ValueError(f"unknown provider {name!r} (mock is for tests only)")
