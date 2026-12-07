"""Minimal OpenAI-compatible chat client built on the standard library only.

Configuration comes from the environment, so the same code talks to OpenAI,
Groq, Gemini's OpenAI-compatible endpoint, Arena, or a local Ollama server:

* ``REPODOCTOR_API_KEY``  - required
* ``REPODOCTOR_BASE_URL`` - default ``https://api.openai.com/v1``
* ``REPODOCTOR_MODEL``    - default ``gpt-4o-mini``
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

__all__ = [
    "DEFAULT_BASE_URL",
    "DEFAULT_MODEL",
    "LLMConfig",
    "LLMUnavailable",
    "chat",
    "is_configured",
    "load_config",
]

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_MODEL = "gpt-4o-mini"
REQUEST_TIMEOUT_SECONDS = 120

ENV_KEY_VAR = "REPODOCTOR_API_KEY"
ENV_BASE_URL = "REPODOCTOR_BASE_URL"
ENV_MODEL = "REPODOCTOR_MODEL"

Message = Mapping[str, str]


class LLMUnavailable(RuntimeError):
    """Raised when no usable LLM answer can be obtained.

    Covers a missing API key, network failures, non-200 responses, and replies
    that are not a valid chat completion.
    """


@dataclass(frozen=True, slots=True)
class LLMConfig:
    """Resolved connection settings."""

    api_key: str
    base_url: str
    model: str

    @property
    def endpoint(self) -> str:
        """Full chat-completions URL."""
        return f"{self.base_url}/chat/completions"


def load_config(env: Mapping[str, str] | None = None) -> LLMConfig:
    """Read settings from ``env`` (default: ``os.environ``).

    Raises :class:`LLMUnavailable` when the API key is missing or the base URL
    is not an http(s) URL.
    """
    source = os.environ if env is None else env
    api_key = source.get(ENV_KEY_VAR, "").strip()
    if not api_key:
        raise LLMUnavailable(f"{ENV_KEY_VAR} is not set")
    base_url = (source.get(ENV_BASE_URL, "").strip() or DEFAULT_BASE_URL).rstrip("/")
    if not base_url.lower().startswith(("http://", "https://")):
        raise LLMUnavailable(f"{ENV_BASE_URL} must start with http:// or https://")
    model = source.get(ENV_MODEL, "").strip() or DEFAULT_MODEL
    return LLMConfig(api_key=api_key, base_url=base_url, model=model)


def is_configured(env: Mapping[str, str] | None = None) -> bool:
    """Return ``True`` when an API key (and a valid base URL) is available."""
    try:
        load_config(env)
    except LLMUnavailable:
        return False
    return True


def chat(
    messages: Sequence[Message],
    temperature: float = 0.1,
    max_tokens: int = 1500,
) -> str:
    """Send ``messages`` to the configured model and return the reply text."""
    config = load_config()
    payload = {
        "model": config.model,
        "messages": [dict(message) for message in messages],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "repodoctor",
    }
    status, body = _post(
        config.endpoint, headers, json.dumps(payload).encode("utf-8")
    )
    if status != 200:
        raise LLMUnavailable(f"LLM endpoint returned HTTP {status}")
    return _extract_reply(body)


def _post(url: str, headers: Mapping[str, str], data: bytes) -> tuple[int, str]:
    """POST ``data`` and return ``(status, body)``; the one network seam.

    Tests replace this function. Network-level failures become
    :class:`LLMUnavailable`; HTTP error statuses are returned, not raised.
    """
    request = urllib.request.Request(
        url, data=data, headers=dict(headers), method="POST"
    )
    try:
        with urllib.request.urlopen(  # noqa: S310 - scheme validated in load_config
            request, timeout=REQUEST_TIMEOUT_SECONDS
        ) as response:
            return response.status, response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise LLMUnavailable(f"network error: {type(exc).__name__}") from exc


def _extract_reply(body: str) -> str:
    try:
        parsed = json.loads(body)
        content = parsed["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMUnavailable("LLM response was not a valid chat completion") from exc
    if not isinstance(content, str):
        raise LLMUnavailable("LLM response had no text content")
    return content
