#!/usr/bin/env python3
"""Fail when a public source tree contains likely private or secret material.

skillferry's public tree legitimately contains SKILL.md files (the seed
skills), so this auditor forbids runtime/credential filenames and secret
patterns instead of skill files. Run it before every commit and in CI:
``python scripts/audit_public_tree.py .``
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

FORBIDDEN_NAMES = {
    ".DS_Store",
    "Thumbs.db",
    "auth.json",
    "history.jsonl",
    ".codex-global-state.json",
    ".credentials.json",
    "credentials.json",
    "workspace.local.toml",
    "sync.toml",
    ".env",
    ".netrc",
    ".pypirc",
    ".npmrc",
    ".git-credentials",
    ".claude.json",
    "restore.json",
}
FORBIDDEN_NAMES = frozenset(n.casefold() for n in FORBIDDEN_NAMES)
FORBIDDEN_SUFFIXES = (
    ".sqlite",
    ".sqlite-shm",
    ".sqlite-wal",
    ".sqlite3",
    ".db",
    ".secret",
    ".key",
    ".pem",
    ".local.toml",
    ".pfx",
    ".p12",
)
PATTERNS = {
    "Unix user-specific absolute path": re.compile(r"/(?:Users|home)/[^/\\\s<>]+/"),
    "Windows user-specific absolute path": re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+\\"),
    "email address": re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I),
    "OpenAI-style API key": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "GitHub personal token": re.compile(r"\bgh[oprsu]_[A-Za-z0-9]{20,}\b"),
    "GitHub fine-grained token": re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    "bearer token": re.compile(r"\bBearer\s+[A-Za-z0-9._~-]{16,}\b", re.I),
    "private key material": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "AWS access key": re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
}


def linked(path: Path) -> bool:
    return path.is_symlink() or (
        os.name == "nt"
        and bool(os.lstat(path).st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    )


def iter_files(root: Path):
    if (root / ".git").exists():
        names = subprocess.check_output(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
        )
        for name in sorted(set(os.fsdecode(names).split("\0")) - {""}):
            path = root / name
            if any(
                linked(root / parent)
                for parent in path.relative_to(root).parents
                if (root / parent).exists() or (root / parent).is_symlink()
            ):
                raise ValueError("linked path in tracked input")
            if path.exists() or path.is_symlink():
                yield path
        return
    # A clean export has no VCS ignore rules. Inspect every delivered file.
    for path in sorted(root.iterdir()):
        if linked(path) or not path.is_dir():
            yield path
        else:
            yield from iter_files(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    parser.add_argument("--forbid", action="append", default=[], help="additional literal")
    args = parser.parse_args()
    root = args.root.resolve()
    findings: list[str] = []

    for path in iter_files(root):
        relative = path.relative_to(root)
        if {p.casefold() for p in relative.parts[:-1]} & {
            ".agents",
            ".gemini",
            ".antigravity",
            ".zcode",
        }:
            findings.append(f"{relative}: forbidden runtime directory")
        if linked(path) or not path.is_file():
            findings.append(f"{relative}: links and irregular files are forbidden")
            continue
        if path.name.casefold() in FORBIDDEN_NAMES or path.name.casefold().startswith(".env."):
            findings.append(f"{relative}: forbidden private/runtime filename")
        if path.name.casefold().endswith(FORBIDDEN_SUFFIXES):
            findings.append(f"{relative}: forbidden secret-suffix filename")
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append(f"{relative}: opaque binary content requires explicit review")
            continue
        except OSError as exc:
            findings.append(f"{relative}: cannot inspect content: {exc}")
            continue
        for label, pattern in PATTERNS.items():
            if pattern.search(text):
                findings.append(f"{relative}: {label}")
        for literal in args.forbid:
            if literal and literal.casefold() in (str(relative) + "\n" + text).casefold():
                findings.append(f"{relative}: additional forbidden literal")

    if findings:
        print("Public-tree audit failed:", file=sys.stderr)
        for finding in findings:
            print(f"  {finding}", file=sys.stderr)
        return 1
    print(f"Public-tree audit passed: {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
