"""LLM provider abstraction. Keys come ONLY from environment variables (never hard-coded).

LLM_PROVIDER = auto | demo | anthropic | openai     (auto: use whichever API key is set, else demo)
ANTHROPIC_API_KEY / OPENAI_API_KEY, optional LLM_MODEL, OPENAI_BASE_URL.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from abc import ABC, abstractmethod

MAX_RESPONSE_CHARS = 6000


class LLMError(Exception):
    """Any provider failure (network, auth, bad response). Callers fall back to demo mode."""


class LLMProvider(ABC):
    name = "base"
    is_demo = False

    @abstractmethod
    def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 800) -> str: ...


class DemoProvider(LLMProvider):
    """No external service: the assistant answers with its built-in rule-based engine."""
    name = "demo"
    is_demo = True

    def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 800) -> str:
        raise LLMError("Demo provider has no remote model.")


def _post_json(url: str, headers: dict[str, str], payload: dict, timeout: int = 40) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https endpoints
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise LLMError(f"The AI service returned an error (HTTP {exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError("Could not reach the AI service.") from exc
    except json.JSONDecodeError as exc:
        raise LLMError("The AI service returned an unreadable response.") from exc


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str, model: str | None = None):
        self._key = api_key
        self.model = model or os.environ.get("LLM_MODEL", "claude-sonnet-4-5")

    def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 800) -> str:
        data = _post_json("https://api.anthropic.com/v1/messages", {"x-api-key": self._key, "anthropic-version": "2023-06-01"},
                          {"model": self.model, "max_tokens": max_tokens, "system": system, "messages": messages})
        try:
            return "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (KeyError, TypeError) as exc:
            raise LLMError("Unexpected response format from the AI service.") from exc


class OpenAICompatibleProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str | None = None, base_url: str | None = None):
        self._key = api_key
        self.model = model or os.environ.get("LLM_MODEL", "gpt-4o-mini")
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")).rstrip("/")

    def complete(self, system: str, messages: list[dict[str, str]], max_tokens: int = 800) -> str:
        data = _post_json(f"{self.base_url}/chat/completions", {"Authorization": f"Bearer {self._key}"},
                          {"model": self.model, "max_tokens": max_tokens, "messages": [{"role": "system", "content": system}, *messages]})
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Unexpected response format from the AI service.") from exc


def get_provider(env: dict[str, str] | None = None) -> LLMProvider:
    env = env if env is not None else dict(os.environ)
    choice = (env.get("LLM_PROVIDER") or "auto").strip().lower()
    a_key, o_key = env.get("ANTHROPIC_API_KEY", "").strip(), env.get("OPENAI_API_KEY", "").strip()
    if choice == "demo":
        return DemoProvider()
    if choice in ("anthropic", "auto") and a_key:
        return AnthropicProvider(a_key, env.get("LLM_MODEL"))
    if choice in ("openai", "auto") and o_key:
        return OpenAICompatibleProvider(o_key, env.get("LLM_MODEL"), env.get("OPENAI_BASE_URL"))
    return DemoProvider()


def validate_response(text: object) -> str:
    """Reject unusable output and clean it. Raises LLMError when the reply cannot be shown."""
    if not isinstance(text, str):
        raise LLMError("The AI reply was not text.")
    cleaned = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", "", text).strip()
    if len(cleaned) < 2:
        raise LLMError("The AI reply was empty.")
    if len(cleaned) > MAX_RESPONSE_CHARS:
        cleaned = cleaned[:MAX_RESPONSE_CHARS].rsplit(" ", 1)[0] + " ..."
    return cleaned
