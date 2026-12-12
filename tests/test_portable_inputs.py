"""Negative controls with ordinary values, inactive layers and mixed assets."""

import json
import tomllib
from pathlib import Path

import pytest
from conftest import apply_workspace, make_workspace, plan_workspace

from skillferry.cli import main
from skillferry.importers.codex import import_codex
from skillferry.state import load_ledger
from skillferry.transfer import export_workspace
from skillferry.workspace import WorkspaceError, validate_workspace

CANARY = "the ordinary blue notebook"


def contents(root: Path):
    return b"\n".join(p.read_bytes() for p in root.rglob("*") if p.is_file())


@pytest.mark.parametrize(
    "layer", ["base", "platform", "target", "registry-platform", "host", "local"]
)
def test_references_in_all_layers(tmp_path, layer):
    ws = make_workspace(tmp_path)
    file = ws / "notes.md"
    file.write_text(CANARY)
    base = ws / "mcp/servers.toml"
    manifest = ws / "workspace.toml"
    manifest.write_text(
        manifest.read_text().replace("[overlays]", '[overlays]\nhost_dir="machines"')
    )
    host = ws / "machines/workstation.toml"
    host.parent.mkdir()
    host.write_text("# " + CANARY)
    entry = {
        "base": (base, "servers.everything.env"),
        "registry-platform": (base, "servers.everything.platform.windows.env"),
        "target": (ws / "overlays/target/claude.toml", "mcp.servers.everything.env"),
        "platform": (ws / "overlays/platform/windows.toml", "mcp.servers.everything.env"),
        "host": (host, "mcp.servers.everything.env"),
        "local": (ws / "workspace.local.toml", "mcp.servers.everything.env"),
    }
    path, heading = entry[layer]
    with path.open("a") as handle:
        handle.write(f'\n[{heading}]\nMODE = "secret:file/notes.md"\n')
    share = tmp_path / "share"
    export_workspace(ws, share, [])
    assert not (share / file.name).exists()
    assert not (share / "machines").exists()
    assert CANARY.encode() not in contents(share)
    if layer not in ("host", "local"):
        assert b"secret:file/notes.md" in contents(share)
    assert validate_workspace(share)
    path.write_text(path.read_text().replace("secret:file/notes.md", CANARY))
    refused = tmp_path / "rejected"
    refused.mkdir()
    with pytest.raises(WorkspaceError, match="refused") as error:
        export_workspace(ws, refused, [])
    assert CANARY not in str(error.value)
    assert not list(refused.iterdir())


def test_absolute_reference_not_published(tmp_path):
    ws = make_workspace(tmp_path)
    (ws / "mcp/servers.toml").write_text(
        '[servers.example]\ncommand="example"\nenv={MODE="secret:file//private/place"}\n'
    )
    with pytest.raises(WorkspaceError, match="relative"):
        export_workspace(ws, tmp_path / "share", [])


def test_import_classification_and_dependencies(tmp_path):
    home = tmp_path / "agent"
    home.mkdir()
    source = tmp_path / "source"
    source.mkdir()
    for name in ("portable", "ambiguous", "blocked", "invalid", "bad-key"):
        path = source / name
        path.mkdir()
        (path / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: example\nrequires: [missing]\n---\n"
        )
    (source / "invalid/SKILL.md").write_text("---\nname: different\ndescription: demo\n---\n")
    (source / "bad-key/SKILL.md").write_text(
        "---\nname: bad-key\ndescription: demo\nunsupported: true\n---\n"
    )
    (source / "portable/info").write_text('sha256 = "' + "a" * 64 + '"\n')
    for ignored in ("node_modules", "__pycache__", "dist", "build", ".cache"):
        (source / "portable" / ignored).mkdir()
        (source / "portable" / ignored / "output").write_text(CANARY)
    (source / "blocked/notes").write_text('{"token": "' + CANARY + '"}')
    (source / "ambiguous/notes").write_text("a" * 64)
    out = tmp_path / "draft"
    report = import_codex(output=out, codex_home=home, skills_home=source)
    groups = {item.rel: item.classification for item in report.findings}
    assert groups["skills/blocked"] == "SENSITIVE"
    assert groups["skills/portable"] == "PORTABLE"
    for item in ["invalid", "bad-key", "ambiguous", "portable/requires/missing"]:
        assert groups["skills/" + item] == "UNKNOWN"
    assert {p.name for p in (out / "skills/portable").iterdir()} == {"SKILL.md", "info"}
    assert all(not (out / "skills" / s).exists() for s in ("blocked", "ambiguous", "invalid"))
    assert CANARY not in str(report.public_dict()) and CANARY.encode() not in contents(out)


@pytest.mark.parametrize("target", ["codex", "claude"])
def test_omit_invalid_service_and_report_loss(tmp_path, fake_home, capsys, target):
    import tomlkit

    items = {
        "malformed": {"command": "demo", "env": {"BAD-NAME": CANARY}},
        "empty": {"command": "   "},
        "extra": {"command": "demo", "args": {}},
        "bad-type": {"command": "demo", "env": {"COLOR": 3}},
        "sample": {"command": "demo", "args": ["x", "x"], "env": {"COLOR": CANARY}, "other": 5},
    }
    if target == "codex":
        (fake_home / ".codex").mkdir()
        (fake_home / ".codex/config.toml").write_text(tomlkit.dumps({"mcp_servers": items}))
    else:
        (fake_home / ".claude.json").write_text(json.dumps({"mcpServers": items}))
    out = tmp_path / "draft"
    assert (
        main(["import", "--from", target, "--home", str(fake_home), "--output", str(out), "--json"])
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert CANARY not in str(report) and CANARY.encode() not in contents(out)
    assert sum(f["action"] == "skipped" for f in report["findings"]) >= 5
    assert validate_workspace(out)
    entries = tomllib.loads((out / "mcp/servers.toml").read_text())["servers"]
    assert set(entries) == {"sample"} and entries["sample"]["env"]["COLOR"] == "secret:env/COLOR"


@pytest.mark.parametrize("command", ["status", "plan", "doctor", "apply"])
def test_invalid_json_and_text_commands_do_not_echo_literals(
    tmp_path, fake_home, state_dir, capsys, command
):
    ws = make_workspace(tmp_path)
    (ws / "mcp/servers.toml").write_text(
        f'[servers.demo]\ncommand="demo"\nenv={{MODE="{CANARY}"}}\n'
    )
    args = [command, "--home", str(fake_home), "--workspace", str(ws)]
    assert main([*args, "--json"]) == 1
    assert CANARY not in json.loads(capsys.readouterr().out)["error"]
    assert main(args) == 1
    assert CANARY not in capsys.readouterr().err
    assert main([*args, "--json", "--target", CANARY]) == 1
    assert CANARY not in json.loads(capsys.readouterr().out)["error"]
    assert not state_dir.exists() and not list(fake_home.iterdir())


def test_precedence_and_missing_manifests_leave_files_intact(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    (ws / "overlays/target/codex.toml").write_text('[mcp.servers.everything]\nargs=["target"]\n')
    (ws / "overlays/platform/linux.toml").write_text(
        '[mcp.servers.everything]\nargs=["platform"]\n'
    )
    (ws / "workspace.local.toml").write_text('[mcp.servers.everything]\nargs=["local"]\n')
    opts = {"requested_platform": "linux", "targets": ("codex",)}
    plan = plan_workspace(ws, fake_home, **opts)
    layers = plan.provenance["codex"]["mcp.servers.everything.args"]
    assert layers[-3:] == [
        "overlays/target/codex.toml",
        "overlays/platform/linux.toml",
        "workspace.local.toml",
    ]
    apply_workspace(ws, fake_home, **opts)
    config = fake_home / ".codex/config.toml"
    before = config.read_bytes()
    assert tomllib.loads(before.decode())["mcp_servers"]["everything"]["args"] == ["local"]
    old = load_ledger(ws)
    for rel in ("mcp/servers.toml", "extensions/manifest.toml"):
        file = ws / rel
        original = file.read_bytes()
        file.unlink()
        with pytest.raises(WorkspaceError, match="missing declared"):
            apply_workspace(ws, fake_home, **opts)
        assert config.read_bytes() == before and load_ledger(ws) == old
        file.write_bytes(original)
