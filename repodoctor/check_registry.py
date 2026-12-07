"""Registry and runner for the RepoDoctor check catalogue."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from repodoctor.models import Finding, RepoSnapshot, Severity

__all__ = [
    "CheckBody",
    "CheckFn",
    "Evidence",
    "RegisteredCheck",
    "check",
    "registered_checks",
    "run_all_checks",
]

#: A check body returns ``(evidence, path)`` pairs; the decorator adds identity.
Evidence = tuple[str, str | None]
CheckBody = Callable[[RepoSnapshot], list[Evidence]]
CheckFn = Callable[[RepoSnapshot], list[Finding]]


@dataclass(frozen=True, slots=True)
class RegisteredCheck:
    """A check function plus the metadata shown in reports."""

    check_id: str
    category: str
    description: str
    func: CheckFn


_REGISTRY: list[RegisteredCheck] = []


def check(
    check_id: str, category: str, severity: Severity, title: str, suggestion: str
) -> Callable[[CheckBody], CheckBody]:
    """Register a check body, binding its id, category, severity, and advice."""

    def register(body: CheckBody) -> CheckBody:
        def run(snapshot: RepoSnapshot) -> list[Finding]:
            return [
                Finding(
                    category=category,
                    check_id=check_id,
                    severity=severity,
                    title=title,
                    evidence=evidence,
                    path=path,
                    suggestion=suggestion,
                )
                for evidence, path in body(snapshot)
            ]

        _REGISTRY.append(RegisteredCheck(check_id, category, title, run))
        return body

    return register


def registered_checks() -> tuple[RegisteredCheck, ...]:
    """Return every registered check in declaration order."""
    return tuple(_REGISTRY)


def run_all_checks(snapshot: RepoSnapshot) -> list[Finding]:
    """Run every registered check; a failing check becomes an ``info`` finding."""
    findings: list[Finding] = []
    for entry in _REGISTRY:
        try:
            findings.extend(entry.func(snapshot))
        except Exception as exc:  # noqa: BLE001 - one bad check must not abort the audit
            findings.append(
                Finding(
                    category=entry.category,
                    check_id=entry.check_id,
                    severity="info",
                    title=f"Check failed to run: {entry.check_id}",
                    evidence=f"{type(exc).__name__}: {exc}"[:200],
                    path=None,
                    suggestion="RepoDoctor bug: this rule's result is missing from the report.",
                )
            )
    return findings
