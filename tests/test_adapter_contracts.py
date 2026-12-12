"""End-to-end adapter contracts. Expected paths are independent of the adapters."""

import json
import tomllib

import pytest
from conftest import apply_workspace, make_workspace, plan_workspace

from skillferry import io_ops
from skillferry.cli import main
from skillferry.io_ops import ApplyError, apply_plan
from skillferry.planner import build_plan
from skillferry.state import ledger_file, workspace_id
from skillferry.workspace import validate_workspace

TARGETS = {
    "antigravity": (
        ".gemini/config/skills",
        ".gemini/config/AGENTS.md",
        ".gemini/config/mcp_config.json",
    ),
    "zcode": (".zcode/skills", ".zcode/AGENTS.md", ".zcode/cli/config.json"),
    "codex": (".agents/skills", ".codex/AGENTS.md", ".codex/config.toml"),
    "claude": (".claude/skills", ".claude/CLAUDE.md", ".claude.json"),
    "dsh": (".agents/skills", ".dsh/AGENTS.md", ".dsh/profiles/web/cordis.patch.yml"),
}


@pytest.fixture(params=TARGETS)
def adapter(request, tmp_path, fake_home, state_dir):
    target = request.param
    ws = make_workspace(tmp_path)
    skills, rules, config = (fake_home / path for path in TARGETS[target])
    return target, ws, skills, rules, config


def invoke(ws, home, capsys, code, *args):
    status = main([*args, "--workspace", str(ws), "--home", str(home), "--json"])
    result = capsys.readouterr()
    assert not result.err
    data = json.loads(result.out)
    assert status == code, data
    return data


def test_paths_grades_protected_entries_and_rollback(adapter, fake_home, monkeypatch):
    target, ws, skills, rules, config = adapter
    options = {"targets": (target,)}
    config.parent.mkdir(parents=True, exist_ok=True)
    preserved = {
        "codex": b"# leave this comment\n[other]\nkey = 9\n",
        "antigravity": b'{"other": {"key": 9}}\n',
        "zcode": b'{"other": {"key": 9}}\n',
        "claude": b'{"other": {"key": 9}}\n',
        "dsh": b"# preserve this line\r\n",
    }[target]
    config.write_bytes(preserved)
    rules.parent.mkdir(exist_ok=True)
    rules.write_bytes(b"\xef\xbb\xbfmy instructions\r\n")
    plan = plan_workspace(ws, fake_home, **options)
    grades = {item.kind: item.grade for item in plan.grades}
    assert grades["skill"] == "native"
    assert grades["rules"] in {"native", "translated"}
    assert grades["mcp"] in {"native", "translated", "degraded"}
    assert len([c for c in plan.changes if c.kind == "mcp"]) == 1
    apply_plan(plan)
    skill = skills / "release-checklist/SKILL.md"
    assert skill.is_file() and rules.read_bytes().startswith(b"\xef\xbb\xbfmy instructions\r\n")
    if target in {"claude", "antigravity", "zcode"}:
        assert json.loads(config.read_bytes())["other"] == {"key": 9}
    else:
        assert config.read_bytes().startswith(preserved)
    assert not plan_workspace(ws, fake_home, **options).changes
    ledger = ledger_file(workspace_id(ws))
    before = {f: f.read_bytes() for f in [ledger, skill, config, rules]}
    (ws / "mcp/servers.toml").write_text('[servers.node_repl]\ncommand = "placeholder"\n')
    assert any("protected" in c.reason for c in plan_workspace(ws, fake_home, **options).conflicts)
    (ws / "mcp/servers.toml").write_text('[servers.everything]\ncommand = "changed"\n')
    (ws / "instructions/global.md").write_text("next")
    (ws / "skills/release-checklist/SKILL.md").open("a").write("next")
    (ws / "workspace.local.toml").write_text(
        f'[protect]\npaths=["{rules.relative_to(fake_home).as_posix()}"]\n'
    )
    assert any(c.kind == "protect" for c in plan_workspace(ws, fake_home, **options).conflicts)
    (ws / "workspace.local.toml").unlink()

    def fail(data, **kwargs):
        raise OSError

    monkeypatch.setattr(io_ops, "save_ledger", fail)
    with pytest.raises(ApplyError, match="rollback verified"):
        apply_workspace(ws, fake_home, **options)
    assert all(f.read_bytes() == value for f, value in before.items())


def test_resolve_rotated_secret_at_apply_only(adapter, fake_home, capsys, monkeypatch, state_dir):
    target, ws, _, _, config = adapter
    args = ["--target", target]
    original = "apricot blossom"
    rotated = "other garden"
    reference = ws / "notes"
    reference.write_text(original)
    (ws / "mcp/servers.toml").write_text(
        '[servers.sample]\ncommand="sample"\n[servers.sample.env]\nMODE="secret:file/notes"\n'
    )
    with monkeypatch.context() as guard:

        def fail(*args, **kwargs):
            pytest.fail("unexpected expansion in preview")

        guard.setattr("skillferry.render.mcp.resolve_secret", fail)
        for command, expected in (("plan", 0), ("doctor", 2), ("status", 0)):
            preview = invoke(ws, fake_home, capsys, expected, command, *args)
            assert preview["pending_verification"] and original not in str(preview)
    assert not config.exists()
    cli = ["apply", "--yes", *args]
    assert invoke(ws, fake_home, capsys, 0, *cli)["applied"]
    assert original in config.read_text()
    result = invoke(ws, fake_home, capsys, 0, "doctor", *args)
    assert result["diagnostics"][target]["secret_values"] == "unknown"
    assert original not in str(result)
    invoke(ws, fake_home, capsys, 1, "doctor", "--strict", *args)
    before = list(state_dir.rglob("restore.json"))
    reference.write_text(rotated)
    result = invoke(ws, fake_home, capsys, 3, *cli)
    assert original not in str(result) and rotated not in str(result)
    assert original in config.read_text()
    assert list(state_dir.rglob("restore.json")) == before
    resolve = ["--resolve", f"mcp:{target}:sample=overwrite"]
    result = invoke(ws, fake_home, capsys, 0, *cli, *resolve)
    assert result["applied"] and not result["pending_verification"]
    assert rotated in config.read_text()
    assert not invoke(ws, fake_home, capsys, 0, *cli, *resolve)["applied"]
    assert not invoke(ws, fake_home, capsys, 0, *cli)["applied"]
    reports = [*state_dir.rglob("*.json"), *state_dir.rglob("*.redacted")]
    assert any(p.name.endswith(".redacted") for p in reports)
    for path in reports:
        if (
            path.name.startswith("ws-")
            or path.name.endswith(".redacted")
            or path.name == "restore.json"
        ):
            assert all(value not in path.read_text() for value in (original, rotated))


def test_foreign_mcp_owner_not_adopted(adapter, tmp_path, fake_home):
    target, ws, _, _, config = adapter
    apply_workspace(ws, fake_home, targets=(target,))
    other = make_workspace(tmp_path, name="peer")
    manifest = other / "workspace.toml"
    manifest.write_text(manifest.read_text().replace("common =", "blocks.other ="))
    before = config.read_bytes()
    plan = plan_workspace(other, fake_home, targets=(target,))
    assert any(c.kind == "mcp" and "another workspace" in c.reason for c in plan.conflicts)
    (other / "mcp/servers.toml").write_text("[servers]\n")
    apply_workspace(other, fake_home, targets=(target,))
    assert config.read_bytes() == before


def test_adopt_existing_and_reject_edited_delete(adapter, fake_home):
    target, ws, _, _, config = adapter
    options = {"targets": (target,)}
    (ws / "mcp/servers.toml").write_text('[servers.sample]\ncommand="test-command"\n')
    apply_workspace(ws, fake_home, **options)
    ledger_file(workspace_id(ws)).unlink()
    assert not plan_workspace(ws, fake_home, **options).conflicts
    apply_workspace(ws, fake_home, **options)
    assert not plan_workspace(ws, fake_home, **options).changes
    config.write_bytes(config.read_bytes().replace(b"test-command", b"edited-command"))
    (ws / "mcp/servers.toml").write_text("[servers]\n")
    plan = plan_workspace(ws, fake_home, **options)
    assert any(c.kind == "mcp" and c.name == "sample" for c in plan.conflicts)
    apply_workspace(ws, fake_home, resolutions={f"mcp:{target}:sample": "keep-local"}, **options)
    assert b"edited-command" in config.read_bytes()


def test_reject_same_rule_block_in_another_workspace(adapter, tmp_path, fake_home):
    target, ws, _, rules, _ = adapter
    apply_workspace(ws, fake_home, targets=(target,))
    prior = rules.read_bytes()
    peer = make_workspace(tmp_path, name="peer")
    (peer / "mcp/servers.toml").write_text("[servers]\n")
    second = plan_workspace(peer, fake_home, targets=(target,))
    assert any(c.kind == "rules" and "another workspace" in c.reason for c in second.conflicts)
    assert rules.read_bytes() == prior


def test_dsh_quoted_scalars_and_legacy_patch(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    (ws / "mcp/servers.toml").write_text(
        '[servers.true]\ncommand="one"\n[servers.123]\ncommand="two"\n'
    )
    apply_workspace(ws, fake_home, targets=("dsh",))
    config = fake_home / TARGETS["dsh"][2]
    current = config.read_bytes()
    assert b'serverName: "true"' in current and b'serverName: "123"' in current
    config.write_bytes(current.replace(b'"true"', b"true").replace(b'"123"', b"123"))
    apply_workspace(ws, fake_home, targets=("dsh",))
    assert current == config.read_bytes()
    assert not plan_workspace(ws, fake_home, targets=("dsh",)).changes
    (ws / "mcp/servers.toml").write_text('[servers.true]\ncommand="one"\n')
    apply_workspace(ws, fake_home, targets=("dsh",))
    assert b"mcp-123" not in config.read_bytes() and b"mcp-true" in config.read_bytes()
    profile = fake_home / ".dsh/profiles/alternate/cordis.patch.yml"
    profile.parent.mkdir(parents=True)
    profile.write_bytes(config.read_bytes())
    (ws / "mcp/servers.toml").write_text("[servers]\n")
    apply_plan(build_plan(ws, home=str(fake_home), targets=("dsh",), dsh_profile="alternate"))
    assert b"mcp-true" in profile.read_bytes()


@pytest.mark.parametrize("custom", [True, False])
def test_claude_roundtrip_locations(tmp_path, state_dir, fake_home, custom, capsys):
    ws = make_workspace(tmp_path)
    root = tmp_path / "custom" if custom else fake_home / ".claude"
    path = root / ".claude.json" if custom else fake_home / ".claude.json"
    opts = ["--claude-home", str(root)] if custom else []
    invoke(ws, fake_home, capsys, 0, "apply", "--target", "claude", "--yes", *opts)
    assert path.is_file()
    assert (root / "skills/setup-skillferry/SKILL.md").is_file()
    output = tmp_path / "draft"
    args = ["import", "--from", "claude", "--home", str(fake_home), "--output", str(output)]
    assert main([*args, *opts, "--json"]) == 0
    json.loads(capsys.readouterr().out)
    validate_workspace(output)
    assert "everything" in tomllib.loads((output / "mcp/servers.toml").read_text())["servers"]
    if not custom:
        legacy = root / ".claude.json"
        legacy.write_text("{}")
        before = path.read_bytes()
        invoke(ws, fake_home, capsys, 3, "apply", "--yes", "--target", "claude")
        assert path.read_bytes() == before and legacy.read_text() == "{}"
        assert (
            main(
                [
                    "import",
                    "--from",
                    "claude",
                    "--home",
                    str(fake_home),
                    "--output",
                    str(tmp_path / "second"),
                    "--json",
                ]
            )
            == 1
        )
        assert "both" in json.loads(capsys.readouterr().out)["error"]


def test_dsh_cannot_override_a_peer_block_with_distinct_services(tmp_path, fake_home, state_dir):
    first = make_workspace(tmp_path)
    apply_workspace(first, fake_home, targets=("dsh",))
    path = fake_home / TARGETS["dsh"][2]
    old = path.read_bytes()
    peer = make_workspace(tmp_path, name="other")
    manifest = peer / "workspace.toml"
    manifest.write_text(manifest.read_text().replace("common =", "blocks.peer ="))
    (peer / "mcp/servers.toml").write_text('[servers.other]\ncommand="demo"\n')
    plan = plan_workspace(
        peer, fake_home, targets=("dsh",), resolutions={"mcp:dsh:block": "overwrite"}
    )
    assert any(c.kind == "mcp" and "another workspace" in c.reason for c in plan.conflicts)
    with pytest.raises(ApplyError):
        apply_plan(plan)
    assert path.read_bytes() == old


def test_claude_config_environment_and_home_isolation(tmp_path, fake_home, state_dir, monkeypatch):
    from skillferry.importers.claude import import_claude

    ws = make_workspace(tmp_path)
    custom = tmp_path / "custom"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(custom))
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "base")
    apply_plan(build_plan(ws, targets=("claude",)))
    assert (custom / ".claude.json").exists()
    out = tmp_path / "draft"
    import_claude(output=out)
    assert "everything" in (out / "mcp/servers.toml").read_text()
    apply_plan(build_plan(ws, targets=("claude",), home=str(fake_home)))
    assert (fake_home / ".claude.json").exists()
