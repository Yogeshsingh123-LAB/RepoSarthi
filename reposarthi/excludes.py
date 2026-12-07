"""Path exclusion rules for ``--exclude`` (pure string matching, no I/O)."""

from __future__ import annotations

import fnmatch
from collections.abc import Iterable

__all__ = ["is_excluded", "normalize_patterns"]


def normalize_patterns(patterns: Iterable[str]) -> tuple[str, ...]:
    """Return sorted, de-duplicated patterns with ``./`` and trailing ``/`` removed.

    Backslashes become ``/`` so Windows-style input behaves the same. Empty
    patterns are dropped.
    """
    cleaned: set[str] = set()
    for raw in patterns:
        pattern = raw.strip().replace("\\", "/")
        while pattern.startswith("./"):
            pattern = pattern[2:]
        pattern = pattern.rstrip("/")
        if pattern:
            cleaned.add(pattern)
    return tuple(sorted(cleaned))


def is_excluded(relative: str, patterns: Iterable[str]) -> bool:
    """Return ``True`` when the project-relative POSIX path ``relative`` is excluded.

    A pattern excludes the path equal to it, everything beneath that path, and
    anything matching it as a glob (``*`` also matches ``/``, so ``*.log`` hits
    ``a/b/c.log`` and ``*/examples`` hits ``pkg/examples``).
    """
    parts = relative.split("/")
    # The path itself plus each ancestor directory: excluding a directory (or a
    # glob that matches one) excludes everything beneath it.
    candidates = ["/".join(parts[: index + 1]) for index in range(len(parts))]
    for pattern in patterns:
        if relative.startswith(pattern + "/"):
            return True
        if any(fnmatch.fnmatchcase(candidate, pattern) for candidate in candidates):
            return True
    return False
