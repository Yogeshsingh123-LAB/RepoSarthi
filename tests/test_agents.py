"""Tests for :mod:`reposarthi.agents` with a fake HTTP transport."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from reposarthi import llm
from reposarthi.agents import (
    read_contents,
    review_architecture,
    review_security,
    review_tests,
    run_agents,
)
from reposarthi.collector import collect
from reposarthi.models import RepoSnapshot

SECRET_VALUE = "s3cr3t" + "-value-1234"


def completion(text: str) -> str:
    return json.dumps({"choices": [{"message": {"content": text}}]})


def reply_items(reviewer: str = "security") -> str:
    return json.dumps(
        [
            {
                "check_id": f"llm-{reviewer}-weak-hash",
                "severity": "major",
                "title": "Weak hash",
                "evidence": "md5 used for passwords",
                "path": "app.py",
                "suggestion": "Use bcrypt.",
            }
        ]
    )


class FakeTransport:
    def __init__(self, reply: str, status: int = 200) -> None:
        self.reply = reply
        self.status = status
        self.prompts: list[str] = []

    def __call__(self, url: str, headers: Mapping[str, str], data: bytes) -> tuple[int, str]:
        payload = json.loads(data)
        self.prompts.append(payload["messages"][-1]["content"])
        return self.status, completion(self.reply)


def write(root: Path, name: str, text: str) -> None:
    target = root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("REPOSARTHI_API_KEY", "REPOSARTHI_BASE_URL", "REPOSARTHI_MODEL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def snapshot(clean_project: Path) -> RepoSnapshot:
    return collect(str(clean_project))


@pytest.fixture
def configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REPOSARTHI_API_KEY", "key")


def install(monkeypatch: pytest.MonkeyPatch, reply: str, status: int = 200) -> FakeTransport:
    transport = FakeTransport(reply, status)
    monkeypatch.setattr(llm, "_post", transport)
    return transport


# --- reviewers -------------------------------------------------------------


@pytest.mark.usefixtures("configured")
@pytest.mark.parametrize(
    ("reviewer", "category", "name"),
    [
        (review_security, "Security", "security"),
        (review_tests, "Tests", "tests"),
        (review_architecture, "Architecture", "architecture"),
    ],
)
def test_reviewer_parses_valid_json(
    monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot, reviewer: Any, category: str, name: str
) -> None:
    install(monkeypatch, reply_items(name))
    contents = read_contents(snapshot, [Path("app.py")])

    findings = reviewer(snapshot, contents)

    assert len(findings) == 1
    assert findings[0].category == category
    assert findings[0].check_id == f"llm-{name}-weak-hash"
    assert findings[0].severity == "major"
    assert findings[0].path == "app.py"


@pytest.mark.usefixtures("configured")
def test_reviewer_accepts_fenced_json(monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot) -> None:
    install(monkeypatch, "```json\n" + reply_items() + "\n```")
    findings = review_security(snapshot, read_contents(snapshot, [Path("app.py")]))
    assert [f.title for f in findings] == ["Weak hash"]


@pytest.mark.usefixtures("configured")
def test_reviewer_returns_empty_on_garbage(monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot) -> None:
    install(monkeypatch, "I'm sorry, I cannot help with that.")
    assert review_security(snapshot, read_contents(snapshot, [Path("app.py")])) == []


def test_reviewer_raises_without_key_and_sends_nothing(
    monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot
) -> None:
    transport = install(monkeypatch, reply_items())
    with pytest.raises(llm.LLMUnavailable):
        review_security(snapshot, read_contents(snapshot, [Path("app.py")]))
    assert transport.prompts == []


@pytest.mark.usefixtures("configured")
def test_reviewer_sends_exactly_one_prompt_with_all_files(
    monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot
) -> None:
    transport = install(monkeypatch, "[]")
    contents = read_contents(snapshot, [Path("app.py"), Path("lib.py")])

    review_tests(snapshot, contents)

    assert len(transport.prompts) == 1
    prompt = transport.prompts[0]
    assert "=== FILE: app.py ===" in prompt
    assert "=== FILE: lib.py ===" in prompt
    assert "print('hi')" in prompt
    assert "llm-tests-" in prompt
    assert "JSON array" in prompt


@pytest.mark.usefixtures("configured")
def test_reviewer_skips_the_call_when_there_are_no_files(
    monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot
) -> None:
    transport = install(monkeypatch, reply_items())
    assert review_security(snapshot, {}) == []
    assert transport.prompts == []


@pytest.mark.usefixtures("configured")
def test_secrets_are_redacted_before_leaving_the_machine(
    monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot, clean_project: Path
) -> None:
    write(clean_project, "config.py", 'password = "' + SECRET_VALUE + '"\n')
    transport = install(monkeypatch, "[]")
    refreshed = collect(str(clean_project))

    review_security(refreshed, read_contents(refreshed, [Path("config.py")]))

    assert SECRET_VALUE not in transport.prompts[0]
    assert "[REDACTED hardcoded credential]" in transport.prompts[0]


# --- run_agents ------------------------------------------------------------


def test_run_agents_returns_empty_silently_without_key(
    monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot
) -> None:
    transport = install(monkeypatch, reply_items())
    assert run_agents(snapshot) == []
    assert transport.prompts == []


@pytest.mark.usefixtures("configured")
def test_run_agents_runs_three_reviewers(monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot) -> None:
    transport = install(monkeypatch, reply_items())

    findings = run_agents(snapshot)

    assert len(transport.prompts) == 3
    assert [f.category for f in findings] == ["Security", "Tests", "Architecture"]
    # The fake model repeats the same id; each reviewer namespaces it itself.
    assert [f.check_id for f in findings] == [
        "llm-security-weak-hash",
        "llm-tests-security-weak-hash",
        "llm-architecture-security-weak-hash",
    ]


@pytest.mark.usefixtures("configured")
def test_run_agents_swallows_http_failures(monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot) -> None:
    install(monkeypatch, "boom", status=500)
    assert run_agents(snapshot) == []


@pytest.mark.usefixtures("configured")
def test_run_agents_swallows_network_errors(monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot) -> None:
    def down(*_args: Any) -> tuple[int, str]:
        raise llm.LLMUnavailable("network error: URLError")

    monkeypatch.setattr(llm, "_post", down)
    assert run_agents(snapshot) == []


@pytest.mark.usefixtures("configured")
def test_run_agents_on_garbage_returns_empty(monkeypatch: pytest.MonkeyPatch, snapshot: RepoSnapshot) -> None:
    install(monkeypatch, "not json at all")
    assert run_agents(snapshot) == []
