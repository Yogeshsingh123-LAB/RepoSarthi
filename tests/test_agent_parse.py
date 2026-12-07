"""Tests for :mod:`reposarthi.agent_parse`."""

from __future__ import annotations

import json

import pytest

from reposarthi.agent_parse import parse_findings, slugify, strip_fences

KNOWN = {"app.py", "pkg/util.py"}


def item(**overrides: object) -> dict[str, object]:
    base: dict[str, object] = {
        "check_id": "llm-security-sql-injection",
        "severity": "critical",
        "title": "SQL injection",
        "evidence": "query built with f-string",
        "path": "app.py",
        "suggestion": "Use parameters.",
    }
    base.update(overrides)
    return base


def parse(reply: str) -> list:
    return parse_findings(reply, "security", "Security", KNOWN)


def test_valid_array_becomes_findings() -> None:
    findings = parse(json.dumps([item()]))

    assert len(findings) == 1
    finding = findings[0]
    assert finding.category == "Security"
    assert finding.check_id == "llm-security-sql-injection"
    assert finding.severity == "critical"
    assert finding.title == "SQL injection"
    assert finding.evidence == "query built with f-string"
    assert finding.path == "app.py"
    assert finding.suggestion == "Use parameters."


def test_fenced_json_is_accepted() -> None:
    reply = "Here you go:\n```json\n" + json.dumps([item()]) + "\n```\nHope it helps."
    assert [f.title for f in parse(reply)] == ["SQL injection"]


def test_array_embedded_in_prose_is_found() -> None:
    reply = "Findings: " + json.dumps([item()]) + " That is all."
    assert len(parse(reply)) == 1


def test_object_wrapping_findings_key_is_accepted() -> None:
    assert len(parse(json.dumps({"findings": [item()]}))) == 1


@pytest.mark.parametrize(
    "reply", ["", "   ", "garbage", "[not json", "{}", "42", '"text"', "null", "```\n```"]
)
def test_garbage_returns_empty_list(reply: str) -> None:
    assert parse(reply) == []


def test_non_object_and_untitled_items_are_skipped() -> None:
    reply = json.dumps(["text", 3, None, item(title=""), item(title=None), item()])
    assert len(parse(reply)) == 1


def test_unknown_severity_falls_back_to_info() -> None:
    finding = parse(json.dumps([item(severity="catastrophic")]))[0]
    assert finding.severity == "info"


def test_severity_is_case_insensitive() -> None:
    assert parse(json.dumps([item(severity="MAJOR")]))[0].severity == "major"


def test_invented_path_is_dropped_and_known_path_normalised() -> None:
    invented = parse(json.dumps([item(path="/etc/passwd")]))[0]
    windows = parse(json.dumps([item(path="pkg\\util.py")]))[0]
    missing = parse(json.dumps([item(path=None)]))[0]

    assert invented.path is None
    assert windows.path == "pkg/util.py"
    assert missing.path is None


def test_check_id_is_always_namespaced_to_the_reviewer() -> None:
    cases = {
        "llm-security-xss": "llm-security-xss",
        "security-xss": "llm-security-xss",
        "xss": "llm-security-xss",
        "": "llm-security-sql-injection",
        "Weird ID!!": "llm-security-weird-id",
    }
    for raw, expected in cases.items():
        assert parse(json.dumps([item(check_id=raw)]))[0].check_id == expected


def test_missing_check_id_uses_title_slug() -> None:
    entry = item()
    del entry["check_id"]
    assert parse(json.dumps([entry]))[0].check_id == "llm-security-sql-injection"


def test_long_fields_are_truncated_and_whitespace_collapsed() -> None:
    finding = parse(json.dumps([item(evidence="a\n\n  b" + "x" * 900)]))[0]
    assert finding.evidence.startswith("a b")
    assert len(finding.evidence) == 500


def test_slugify_and_strip_fences_helpers() -> None:
    assert slugify("  Hello, World!  ") == "hello-world"
    assert slugify("!!!") == ""
    assert len(slugify("a" * 100)) == 40
    assert strip_fences("```python\nx = 1\n```") == "x = 1"
    assert strip_fences("  plain  ") == "plain"
