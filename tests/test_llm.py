"""Tests for :mod:`repodoctor.llm` using a fake HTTP transport."""

from __future__ import annotations

import http.server
import json
import socket
import threading
import urllib.error
from collections.abc import Iterator, Mapping
from typing import Any

import pytest

from repodoctor import llm
from repodoctor.llm import (
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    LLMUnavailable,
    chat,
    is_configured,
    load_config,
)

MESSAGES = [{"role": "user", "content": "hello"}]


def completion(text: str) -> str:
    return json.dumps({"choices": [{"message": {"role": "assistant", "content": text}}]})


class FakeTransport:
    """Records the request and returns a canned ``(status, body)``."""

    def __init__(self, status: int = 200, body: str | None = None) -> None:
        self.status = status
        self.body = completion("pong") if body is None else body
        self.calls: list[tuple[str, Mapping[str, str], dict[str, Any]]] = []

    def __call__(self, url: str, headers: Mapping[str, str], data: bytes) -> tuple[int, str]:
        self.calls.append((url, headers, json.loads(data)))
        return self.status, self.body


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("REPODOCTOR_API_KEY", "REPODOCTOR_BASE_URL", "REPODOCTOR_MODEL"):
        monkeypatch.delenv(name, raising=False)


def test_defaults_apply_when_only_key_is_set() -> None:
    config = load_config({"REPODOCTOR_API_KEY": "k"})
    assert config.api_key == "k"
    assert config.base_url == DEFAULT_BASE_URL == "https://api.openai.com/v1"
    assert config.model == DEFAULT_MODEL == "gpt-4o-mini"
    assert config.endpoint == "https://api.openai.com/v1/chat/completions"


def test_environment_overrides_and_trailing_slash_trimmed() -> None:
    config = load_config(
        {
            "REPODOCTOR_API_KEY": "k",
            "REPODOCTOR_BASE_URL": "http://localhost:11434/v1/",
            "REPODOCTOR_MODEL": "llama3",
        }
    )
    assert config.endpoint == "http://localhost:11434/v1/chat/completions"
    assert config.model == "llama3"


@pytest.mark.parametrize("key", [None, "", "   "])
def test_missing_key_raises(key: str | None) -> None:
    env = {} if key is None else {"REPODOCTOR_API_KEY": key}
    with pytest.raises(LLMUnavailable, match="REPODOCTOR_API_KEY"):
        load_config(env)


def test_non_http_base_url_is_rejected() -> None:
    with pytest.raises(LLMUnavailable, match="http"):
        load_config({"REPODOCTOR_API_KEY": "k", "REPODOCTOR_BASE_URL": "file:///etc"})


def test_is_configured_reflects_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    assert is_configured() is False
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")
    assert is_configured() is True


def test_chat_without_key_raises_and_makes_no_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = FakeTransport()
    monkeypatch.setattr(llm, "_post", transport)
    with pytest.raises(LLMUnavailable):
        chat(MESSAGES)
    assert transport.calls == []


def test_chat_sends_openai_compatible_request(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPODOCTOR_API_KEY", "secret-key")
    monkeypatch.setenv("REPODOCTOR_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("REPODOCTOR_MODEL", "llama3")
    transport = FakeTransport()
    monkeypatch.setattr(llm, "_post", transport)

    reply = chat(MESSAGES, temperature=0.3, max_tokens=99)

    assert reply == "pong"
    url, headers, payload = transport.calls[0]
    assert url == "http://localhost:11434/v1/chat/completions"
    assert headers["Authorization"] == "Bearer secret-key"
    assert headers["Content-Type"] == "application/json"
    assert payload == {
        "model": "llama3",
        "messages": MESSAGES,
        "temperature": 0.3,
        "max_tokens": 99,
    }


def test_chat_uses_documented_default_parameters(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")
    transport = FakeTransport()
    monkeypatch.setattr(llm, "_post", transport)
    chat(MESSAGES)
    payload = transport.calls[0][2]
    assert payload["temperature"] == 0.1
    assert payload["max_tokens"] == 1500


@pytest.mark.parametrize("status", [400, 401, 429, 500, 204])
def test_non_200_raises(monkeypatch: pytest.MonkeyPatch, status: int) -> None:
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")
    monkeypatch.setattr(llm, "_post", FakeTransport(status=status))
    with pytest.raises(LLMUnavailable, match=str(status)):
        chat(MESSAGES)


@pytest.mark.parametrize(
    "body",
    [
        "not json",
        "{}",
        json.dumps({"choices": []}),
        json.dumps({"choices": [{"message": {}}]}),
        json.dumps({"choices": [{"message": {"content": None}}]}),
    ],
)
def test_malformed_completion_raises(monkeypatch: pytest.MonkeyPatch, body: str) -> None:
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")
    monkeypatch.setattr(llm, "_post", FakeTransport(body=body))
    with pytest.raises(LLMUnavailable):
        chat(MESSAGES)


def test_network_error_is_wrapped(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(llm.urllib.request, "urlopen", refuse)
    with pytest.raises(LLMUnavailable, match="network error"):
        chat(MESSAGES)


class _Handler(http.server.BaseHTTPRequestHandler):
    """Tiny OpenAI-compatible server recording what it received."""

    received: list[dict[str, Any]] = []
    status = 200

    def do_POST(self) -> None:  # noqa: N802 - http.server API
        length = int(self.headers.get("Content-Length", "0"))
        _Handler.received.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "body": json.loads(self.rfile.read(length)),
            }
        )
        body = completion("from server").encode("utf-8")
        self.send_response(_Handler.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: Any) -> None:
        return


@pytest.fixture
def local_server(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    _Handler.received = []
    _Handler.status = 200
    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}/v1"
    monkeypatch.setenv("REPODOCTOR_API_KEY", "local-key")
    monkeypatch.setenv("REPODOCTOR_BASE_URL", base)
    monkeypatch.setenv("REPODOCTOR_MODEL", "llama3")
    yield base
    server.shutdown()
    server.server_close()


def test_real_urllib_round_trip_against_a_local_server(local_server: str) -> None:
    assert chat(MESSAGES) == "from server"

    request = _Handler.received[0]
    assert request["path"] == "/v1/chat/completions"
    assert request["auth"] == "Bearer local-key"
    assert request["body"]["model"] == "llama3"
    assert request["body"]["messages"] == MESSAGES


def test_real_urllib_reports_http_errors_from_a_local_server(local_server: str) -> None:
    _Handler.status = 500
    with pytest.raises(LLMUnavailable, match="500"):
        chat(MESSAGES)


def test_real_urllib_reports_a_closed_port(monkeypatch: pytest.MonkeyPatch) -> None:
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")
    monkeypatch.setenv("REPODOCTOR_BASE_URL", f"http://127.0.0.1:{port}/v1")
    with pytest.raises(LLMUnavailable, match="network error"):
        chat(MESSAGES)


def test_http_error_status_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPODOCTOR_API_KEY", "k")

    def reject(request: Any, **_kwargs: Any) -> Any:
        raise urllib.error.HTTPError(request.full_url, 503, "down", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(llm.urllib.request, "urlopen", reject)
    with pytest.raises(LLMUnavailable, match="503"):
        chat(MESSAGES)
