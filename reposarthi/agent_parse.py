"""Defensive parsing of LLM reviewer replies into :class:`Finding` objects."""

from __future__ import annotations

import json
import re
from collections.abc import Collection
from typing import Any

from reposarthi.models import LLM_CHECK_PREFIX, SEVERITIES, Finding, Severity

__all__ = ["parse_findings", "slugify", "strip_fences"]

MAX_EVIDENCE_CHARS = 500
MAX_TITLE_CHARS = 120
MAX_SUGGESTION_CHARS = 500
MAX_SLUG_CHARS = 40

_FENCE = re.compile(r"```[A-Za-z0-9_-]*[ \t]*\r?\n?(.*?)```", re.DOTALL)
_NON_SLUG = re.compile(r"[^a-z0-9]+")


def strip_fences(text: str) -> str:
    """Return the body of the first Markdown code fence, else ``text`` trimmed."""
    match = _FENCE.search(text)
    return (match.group(1) if match else text).strip()


def slugify(text: str) -> str:
    """Lower-case ``text`` into a short ``a-b-c`` identifier fragment."""
    slug = _NON_SLUG.sub("-", text.lower()).strip("-")
    return slug[:MAX_SLUG_CHARS].strip("-")


def parse_findings(
    reply: str,
    reviewer: str,
    category: str,
    known_paths: Collection[str],
) -> list[Finding]:
    """Turn a model reply into findings; any failure yields ``[]``.

    ``known_paths`` are the files that were actually sent to the model. A path
    the model invents is dropped (set to ``None``) rather than trusted.
    """
    try:
        items = _extract_items(reply)
        findings = [
            finding
            for item in items
            if (finding := _build(item, reviewer, category, known_paths)) is not None
        ]
    except (ValueError, TypeError, AttributeError):
        return []
    return findings


def _extract_items(reply: str) -> list[Any]:
    body = strip_fences(reply)
    for candidate in (body, _outer_brackets(body)):
        if not candidate:
            continue
        try:
            parsed = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            parsed = parsed.get("findings")
        if isinstance(parsed, list):
            return parsed
    return []


def _outer_brackets(text: str) -> str:
    start, end = text.find("["), text.rfind("]")
    return text[start : end + 1] if 0 <= start < end else ""


def _build(
    item: Any, reviewer: str, category: str, known_paths: Collection[str]
) -> Finding | None:
    if not isinstance(item, dict):
        return None
    title = _text(item.get("title"), MAX_TITLE_CHARS)
    if not title:
        return None
    raw_severity = _text(item.get("severity"), 20).lower()
    severity: Severity = next(
        (level for level in SEVERITIES if level == raw_severity), "info"
    )
    slug = _slug_for(item.get("check_id"), title, reviewer)
    return Finding(
        category=category,
        check_id=f"{LLM_CHECK_PREFIX}{reviewer}-{slug}",
        severity=severity,
        title=title,
        evidence=_text(item.get("evidence"), MAX_EVIDENCE_CHARS),
        path=_known_path(item.get("path"), known_paths),
        suggestion=_text(item.get("suggestion"), MAX_SUGGESTION_CHARS),
    )


def _slug_for(raw_id: Any, title: str, reviewer: str) -> str:
    """Derive ``<slug>`` for ``llm-<reviewer>-<slug>`` from the id, else title."""
    candidate = slugify(raw_id) if isinstance(raw_id, str) else ""
    for prefix in (f"{LLM_CHECK_PREFIX}{reviewer}-", LLM_CHECK_PREFIX, f"{reviewer}-"):
        if candidate.startswith(prefix):
            candidate = candidate[len(prefix) :]
            break
    return candidate or slugify(title) or "finding"


def _known_path(value: Any, known_paths: Collection[str]) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip().replace("\\", "/")
    return normalized if normalized in known_paths else None


def _text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]
