"""Light static scan for credential-shaped strings in text files."""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

__all__ = ["MAX_SCAN_BYTES", "SECRET_PATTERNS", "redact", "scan_file", "scan_tree"]

#: Files at or above this size are not scanned (1 MiB).
MAX_SCAN_BYTES = 1_048_576

_BINARY_PROBE_BYTES = 8192

#: (human readable pattern type, compiled expression), evaluated in this order.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("AWS access key ID", re.compile(r"AKIA[0-9A-Z]{16}")),
    (
        "private key block",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    ),
    (
        "hardcoded credential",
        re.compile(
            r"(?:api[_-]?key|secret|password)\s*[:=]\s*['\"][^'\"]{8,}['\"]",
            re.IGNORECASE,
        ),
    ),
)


def redact(text: str) -> str:
    """Replace every credential-shaped match in ``text`` with a placeholder.

    Used before file contents leave the machine, so a secret is never sent to a
    third-party LLM endpoint.
    """
    for name, pattern in SECRET_PATTERNS:
        text = pattern.sub(f"[REDACTED {name}]", text)
    return text


def scan_file(path: Path) -> tuple[str, ...]:
    """Return the pattern types found in ``path``; never returns matched text."""
    try:
        if path.stat().st_size >= MAX_SCAN_BYTES:
            return ()
        raw = path.read_bytes()
    except OSError:
        return ()
    if b"\x00" in raw[:_BINARY_PROBE_BYTES]:
        return ()
    text = raw.decode("utf-8", errors="replace")
    return tuple(name for name, pattern in SECRET_PATTERNS if pattern.search(text))


def scan_tree(
    root: Path, files: Sequence[Path]
) -> list[tuple[Path, tuple[str, ...]]]:
    """Scan relative ``files`` under ``root``, returning sorted matches."""
    matches: list[tuple[Path, tuple[str, ...]]] = []
    for relative in sorted(files, key=lambda path: path.as_posix()):
        kinds = scan_file(root / relative)
        if kinds:
            matches.append((relative, kinds))
    return matches
