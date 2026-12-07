"""Tests for :mod:`repodoctor.secrets`.

Credential-shaped strings are assembled at runtime so this repository never
contains a real-looking secret of its own while still exercising every pattern.
"""

from __future__ import annotations

from pathlib import Path

from repodoctor.secrets import MAX_SCAN_BYTES, SECRET_PATTERNS, scan_file, scan_tree

AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"
PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"
HARDCODED = 'api_key = "' + "s3cr3t-value-1234" + '"'
SECRET_VALUE = "s3cr3t-value-1234"


def test_patterns_cover_the_three_required_kinds() -> None:
    names = [name for name, _pattern in SECRET_PATTERNS]
    assert names == ["AWS access key ID", "private key block", "hardcoded credential"]


def test_scan_file_detects_aws_key(tmp_path: Path) -> None:
    path = tmp_path / "config.py"
    path.write_text(f"{AWS_KEY}\n", encoding="utf-8")
    assert scan_file(path) == ("AWS access key ID",)


def test_scan_file_detects_private_key_blocks(tmp_path: Path) -> None:
    for kind in ("PRIVATE KEY", "RSA PRIVATE KEY", "EC PRIVATE KEY", "OPENSSH PRIVATE KEY"):
        path = tmp_path / "key.txt"
        path.write_text(f"-----BEGIN {kind}-----\nbody\n", encoding="utf-8")
        assert scan_file(path) == ("private key block",)


def test_scan_file_detects_hardcoded_credentials_case_insensitively(
    tmp_path: Path,
) -> None:
    templates = (
        'api_key = "{value}"',
        'API-KEY: "{value}"',
        'password = "{value}"',
        'SECRET="{value}"',
    )
    for template in templates:
        path = tmp_path / "settings.py"
        path.write_text(template.format(value=SECRET_VALUE), encoding="utf-8")
        assert scan_file(path) == ("hardcoded credential",)


def test_scan_file_returns_all_matching_kinds(tmp_path: Path) -> None:
    path = tmp_path / "leak.txt"
    path.write_text(f"{AWS_KEY}\n{PRIVATE_KEY}\n{HARDCODED}\n", encoding="utf-8")
    assert scan_file(path) == (
        "AWS access key ID",
        "private key block",
        "hardcoded credential",
    )


def test_scan_file_ignores_clean_text(tmp_path: Path) -> None:
    path = tmp_path / "app.py"
    path.write_text("def main() -> None:\n    print('hello')\n", encoding="utf-8")
    assert scan_file(path) == ()


def test_scan_file_ignores_short_values(tmp_path: Path) -> None:
    path = tmp_path / "app.py"
    path.write_text('password = "' + "short" + '"\n', encoding="utf-8")
    assert scan_file(path) == ()


def test_scan_file_ignores_binary_files(tmp_path: Path) -> None:
    path = tmp_path / "blob.bin"
    path.write_bytes(b"\x00\x01" + AWS_KEY.encode("ascii"))
    assert scan_file(path) == ()


def test_scan_file_ignores_files_at_size_limit(tmp_path: Path) -> None:
    path = tmp_path / "big.log"
    path.write_bytes(b"x" * MAX_SCAN_BYTES)
    assert scan_file(path) == ()


def test_scan_file_ignores_missing_files(tmp_path: Path) -> None:
    assert scan_file(tmp_path / "absent.txt") == ()


def test_scan_file_never_returns_matched_values(tmp_path: Path) -> None:
    path = tmp_path / "config.py"
    path.write_text(f"{AWS_KEY}\n", encoding="utf-8")
    kinds = scan_file(path)
    assert AWS_KEY not in kinds
    assert all(kind in dict(SECRET_PATTERNS) for kind in kinds)


def test_scan_tree_returns_sorted_matches(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "b").mkdir(parents=True)
    (root / "a").mkdir(parents=True)
    (root / "b" / "leak.py").write_text(f"{AWS_KEY}\n", encoding="utf-8")
    (root / "a" / "leak.py").write_text(f"{PRIVATE_KEY}\n", encoding="utf-8")
    (root / "clean.py").write_text("print('ok')\n", encoding="utf-8")

    matches = scan_tree(
        root, [Path("b/leak.py"), Path("clean.py"), Path("a/leak.py")]
    )

    assert matches == [
        (Path("a/leak.py"), ("private key block",)),
        (Path("b/leak.py"), ("AWS access key ID",)),
    ]
