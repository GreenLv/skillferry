"""Regression cases for workspace, adapter and storage contracts."""

import contextlib
import io
import json
import os
import stat
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

from skillferry.cli import main
from skillferry.importers.claude import import_claude
from skillferry.io_ops import ApplyError, apply_plan
from skillferry.planner import build_plan


@pytest.fixture
def case(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("SKILLFERRY_STATE_DIR", str(tmp_path / "state"))
    for key in ("CODEX_HOME", "CLAUDE_HOME", "DSH_HOME", "DSH_PROFILE"):
        monkeypatch.delenv(key, raising=False)
    assert main(["init", str(ws)]) == 0
    (ws / "instructions/global.md").write_text("Shared rule\n")
    (ws / "mcp/servers.toml").write_text('[servers.demo]\ncommand = "demo"\n')
    (ws / "skills/example").mkdir()
    (ws / "skills/example/SKILL.md").write_text("---\nname: example\ndescription: Demo\n---\n")

    def plan(*targets, **kwargs):
        return build_plan(ws, home=str(home), targets=targets, **kwargs)

    return ws, home, plan


def test_shared_skill_stays_after_narrowing_targets(case):
    ws, home, plan = case
    apply_plan(plan("codex", "dsh"))
    md = ws / "skills/example/SKILL.md"
    md.write_text(md.read_text().replace("description:", "targets: [codex]\ndescription:"))
    apply_plan(plan("codex", "dsh"))
    assert (home / ".agents/skills/example/SKILL.md").is_file()


def test_claude_user_scope(case):
    _, home, plan = case
    apply_plan(plan("claude"))
    assert (home / ".claude.json").is_file()


def test_claude_import_user_scope(case, tmp_path):
    _, home, _ = case
    (home / ".claude").mkdir()
    (home / ".claude.json").write_text('{"mcpServers":{"demo":{"command":"demo"}}}')
    out = tmp_path / "out"
    with patch.object(Path, "home", return_value=home):
        import_claude(output=out)
    assert "demo" in tomllib.loads((out / "mcp/servers.toml").read_text())["servers"]


def test_marker_local_edit(case):
    _, home, plan = case
    apply_plan(plan("codex"))
    dst = home / ".codex/AGENTS.md"
    dst.write_text(dst.read_text().replace("Shared rule", "Local rule"))
    p = plan("codex")
    assert p.conflicts
    assert "Local rule" in dst.read_text()


def test_unowned_marker_preserved(case):
    _, home, plan = case
    dst = home / ".codex/AGENTS.md"
    dst.parent.mkdir()
    dst.write_text(
        "<!-- BEGIN SKILLFERRY RULES other -->\nLocal rule\n<!-- END SKILLFERRY RULES other -->\n"
    )
    p = plan("codex")
    assert not p.conflicts
    apply_plan(p)
    assert "Local rule" in dst.read_text()


def test_codex_preserves_timeout(case):
    _, home, plan = case
    dst = home / ".codex/config.toml"
    dst.parent.mkdir()
    dst.write_text('[mcp_servers.demo]\ncommand = "demo"\nstartup_timeout_sec = 120\n')
    p = plan("codex")
    assert not p.conflicts
    apply_plan(p)
    assert tomllib.loads(dst.read_text())["mcp_servers"]["demo"].get("startup_timeout_sec") == 120


def test_codex_same_name_http_is_conflict(case):
    _, home, plan = case
    dst = home / ".codex/config.toml"
    dst.parent.mkdir()
    dst.write_text('[mcp_servers.demo]\nurl = "https://example.invalid"\n')
    assert plan("codex").conflicts


def test_dsh_new_server_is_safe_addition(case):
    ws, _, plan = case
    apply_plan(plan("dsh"))
    with (ws / "mcp/servers.toml").open("a") as f:
        f.write('[servers.second]\ncommand = "second"\n')
    assert not plan("dsh").conflicts


def test_custom_registry_is_used(case):
    ws, _, plan = case
    m = ws / "workspace.toml"
    (ws / "mcp/servers.toml").rename(ws / "mcp/custom.toml")
    m.write_text(m.read_text().replace("mcp/servers.toml", "mcp/custom.toml"))
    assert any(g.kind == "mcp" and g.name == "demo" for g in plan("codex").grades)


def test_backup_distinct_names_on_rollback(case):
    ws, home, plan = case
    src = ws / "skills/example"
    (src / "a").mkdir()
    (src / "a/b").write_text("first")
    (src / "a__b").write_text("second")
    apply_plan(plan("codex"))
    (src / "a/b").write_text("first v2")
    (src / "a__b").write_text("second v2")
    with patch("skillferry.io_ops.save_ledger", side_effect=OSError("simulated failure")):
        with pytest.raises(ApplyError):
            apply_plan(plan("codex"))
    assert (home / ".agents/skills/example/a/b").read_text() == "first"


@pytest.mark.skipif(os.name == "nt", reason="POSIX mode bits")
def test_raw_backup_permissions(case):
    _, home, plan = case
    dst = home / ".codex/config.toml"
    dst.parent.mkdir()
    dst.write_text("# existing configuration\n")
    dst.chmod(0o644)
    backup = apply_plan(plan("codex"))
    assert stat.S_IMODE((backup / "codex/0/config.toml").stat().st_mode) == 0o600


def test_noop_apply_json(case):
    ws, home, plan = case
    apply_plan(plan("codex"))
    with contextlib.redirect_stdout(io.StringIO()) as out:
        assert (
            main(
                [
                    "apply",
                    "--workspace",
                    str(ws),
                    "--home",
                    str(home),
                    "--target",
                    "codex",
                    "--json",
                    "--yes",
                ]
            )
            == 0
        )
    json.loads(out.getvalue())


def test_local_file_reference_stays_local_on_export(case, tmp_path):
    ws, _, _ = case
    (ws / "mcp/servers.toml").write_text(
        '[servers.demo]\ncommand = "demo"\n[servers.demo.env]\nVALUE = "secret:file/demo.secret"\n'
    )
    (ws / "demo.secret").write_text("synthetic-placeholder")
    out = tmp_path / "public"
    assert main(["export", str(out), "--workspace", str(ws)]) == 0
    assert not (out / "demo.secret").exists()


def test_invalid_env_does_not_echo_input(case):
    ws, home, _ = case
    (ws / "mcp/servers.toml").write_text(
        '[servers.demo]\ncommand = "demo"\n[servers.demo.env]\nVALUE = "synthetic-placeholder"\n'
    )
    with contextlib.redirect_stdout(io.StringIO()) as out:
        assert main(["plan", "--workspace", str(ws), "--home", str(home), "--json"]) != 0
    assert "synthetic-placeholder" not in out.getvalue()


def test_source_target_drift_while_confirming(case):
    ws, home, plan = case
    apply_plan(plan("codex"))
    (ws / "instructions/global.md").write_text("Revised rule\n")
    p = plan("codex")
    dst = home / ".codex/AGENTS.md"
    dst.write_text(dst.read_text() + "New unmanaged note\n")
    with pytest.raises(ApplyError):
        apply_plan(p)
    assert "New unmanaged note" in dst.read_text()


def test_bad_target_in_overlay_cannot_remove_server(case):
    from skillferry.workspace import WorkspaceError

    ws, home, plan = case
    apply_plan(plan("codex"))
    (ws / "overlays/target/codex.toml").write_text('[mcp.servers.demo]\ntargets = ["codxe"]\n')
    with pytest.raises(WorkspaceError):
        plan("codex")
    target = home / ".codex/config.toml"
    assert "demo" in tomllib.loads(target.read_text()).get("mcp_servers", {})


def test_custom_extension_manifest(case):
    ws, _, plan = case
    m = ws / "workspace.toml"
    m.write_text(m.read_text().replace("extensions/manifest.toml", "extensions/alternate.toml"))
    (ws / "extensions/alternate.toml").write_text(
        '[extensions.demo]\nversion="1.0.0"\n[extensions.demo.source]\n'
        'kind="manual"\ninstructions="Follow installation instructions"\n'
    )
    assert any(g.kind == "extension" and g.name == "demo" for g in plan("codex").grades)
