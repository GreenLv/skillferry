"""export and the public-tree auditor never leak secrets."""

from __future__ import annotations

import subprocess
import sys

import pytest
from conftest import REPO_ROOT, make_workspace

from skillferry.cli import _export_shareable

FAKE_TOKEN = "ghp_" + "X" * 24


def test_export_preserves_references_and_copies_assets(tmp_path):
    ws = make_workspace(tmp_path)
    destination = tmp_path / "share"
    _export_shareable(ws, destination, [])
    assert (destination / "workspace.toml").is_file()
    assert (destination / "skills" / "release-checklist" / "SKILL.md").is_file()
    assert not (destination / "workspace.local.toml").exists()


def test_export_refuses_secret_content(tmp_path):
    ws = make_workspace(tmp_path)
    (ws / "skills" / "release-checklist" / "SKILL.md").write_text(
        "---\nname: release-checklist\ndescription: x\n---\nleaked token: " + FAKE_TOKEN + "\n",
        encoding="utf-8",
    )
    destination = tmp_path / "share"
    with pytest.raises(Exception, match="refused"):
        _export_shareable(ws, destination, [])
    assert not destination.exists()


def test_export_refuses_forbidden_literal(tmp_path):
    ws = make_workspace(tmp_path)
    (ws / "instructions" / "global.md").write_text(
        "company-confidential phrase here\n", encoding="utf-8"
    )
    destination = tmp_path / "share"
    with pytest.raises(Exception, match="refused"):
        _export_shareable(ws, destination, ["company-confidential"])
    assert not destination.exists()


def test_export_refuses_sensitive_assignment_after_first_line(tmp_path):
    ws = make_workspace(tmp_path)
    (ws / "instructions" / "global.md").write_text(
        "# heading\npassword = hunter2\n", encoding="utf-8"
    )
    destination = tmp_path / "share"
    with pytest.raises(Exception, match="refused"):
        _export_shareable(ws, destination, [])
    assert not destination.exists()


def test_export_refuses_opaque_binary(tmp_path):
    ws = make_workspace(tmp_path)
    asset = ws / "skills" / "release-checklist" / "assets" / "opaque.bin"
    asset.parent.mkdir()
    asset.write_bytes(b"\xffopaque")
    destination = tmp_path / "share"
    with pytest.raises(Exception, match="refused"):
        _export_shareable(ws, destination, [])
    assert not destination.exists()


def test_export_skips_runtime_state(tmp_path):
    ws = make_workspace(tmp_path)
    (ws / "state").mkdir()
    (ws / "state" / "ledger.json").write_text("{}", encoding="utf-8")
    (ws / "auth.json").write_text("{}", encoding="utf-8")
    destination = tmp_path / "share"
    _export_shareable(ws, destination, [])
    assert not (destination / "state").exists()
    assert not (destination / "auth.json").exists()


def copy_public_inputs(copy):
    import os
    import shutil

    if not (REPO_ROOT / ".git").exists():
        shutil.copytree(
            REPO_ROOT,
            copy,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".ruff_cache", "dist"),
        )
        return
    names = subprocess.check_output(["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--cached"])
    for name in os.fsdecode(names).split("\0"):
        if not name or not (REPO_ROOT / name).exists():
            continue
        dst = copy / name
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(REPO_ROOT / name, dst, follow_symlinks=False)


def test_audit_public_tree_passes_repo_tree(tmp_path):
    # Copy the repo (excluding .git) and run the auditor on the copy.
    copy = tmp_path / "repo"
    copy_public_inputs(copy)
    result = subprocess.run(
        [sys.executable, str(copy / "scripts" / "audit_public_tree.py"), str(copy)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_audit_public_tree_fails_on_token(tmp_path):
    copy = tmp_path / "repo"
    copy_public_inputs(copy)
    (copy / "leak.md").write_text(FAKE_TOKEN, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(copy / "scripts" / "audit_public_tree.py"), str(copy)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "leak.md" in result.stderr


def test_audit_rejects_nested_client_folders(tmp_path):
    for directory in (".agents", ".gemini", ".antigravity", ".zcode"):
        folder = tmp_path / "examples" / directory
        folder.mkdir(parents=True)
        (folder / "settings.json").write_text("{}", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts/audit_public_tree.py"), str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert result.stderr.count("forbidden runtime directory") == 4


def test_audit_public_tree_fails_on_opaque_binary(tmp_path):
    copy = tmp_path / "repo"
    copy_public_inputs(copy)
    (copy / "opaque.bin").write_bytes(b"\xff" + FAKE_TOKEN.encode())
    result = subprocess.run(
        [sys.executable, str(copy / "scripts" / "audit_public_tree.py"), str(copy)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "opaque.bin" in result.stderr


def test_audit_public_tree_allows_skill_files(tmp_path):
    copy = tmp_path / "repo"
    copy_public_inputs(copy)
    assert (copy / "skills" / "release-checklist" / "SKILL.md").is_file()
    result = subprocess.run(
        [sys.executable, str(copy / "scripts" / "audit_public_tree.py"), str(copy)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
