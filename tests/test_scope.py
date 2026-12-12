"""Dependency ordering, scope, provenance, version pins and diagnosis."""

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from conftest import apply_workspace, make_workspace, plan_workspace

from skillferry.cli import main
from skillferry.io_ops import apply_plan
from skillferry.routing import DependencyError
from skillferry.state import load_ledger
from skillferry.workspace import WorkspaceError, validate_workspace


def skill(root: Path, name: str, *, deps="", body="sample"):
    path = root / "skills" / name / "SKILL.md"
    path.parent.mkdir()
    path.write_bytes(
        (f"---\nname: {name}\ndescription: example\nversion: 1\n{deps}---\n{body}\n").encode()
    )
    return path


def route(ws, content):
    (ws / "workspace.local.toml").write_text(content, encoding="utf-8")


def run(ws, home, *args):
    return main([*args, "--workspace", str(ws), "--home", str(home), "--json"])


def test_scoped_cli_dependencies_restore(tmp_path, state_dir, fake_home, capsys):
    ws = make_workspace(tmp_path)
    common = skill(ws, "common")
    first = skill(ws, "first")
    second = skill(ws, "second")
    initial = (
        '[skills.routes.first]\nrequires = ["common"]\n'
        '[skills.routes.second]\nrequires = ["common"]\n'
    )
    route(ws, initial)
    options = ["--target", "codex", "--skill", "first", "--skill", "second"]
    assert run(ws, fake_home, "apply", "--yes", *options) == 0
    payload = json.loads(capsys.readouterr().out)
    assert {c["name"] for c in payload["changes"]} == {"first", "second", "common"}
    assert len(payload["changes"]) == 3
    assert not (fake_home / ".codex").exists()
    dest = fake_home / ".agents/skills"
    assert not (dest / "release-checklist").exists()
    expected = (dest / "second/SKILL.md").read_bytes()
    second.write_bytes(second.read_bytes() + b"unselected")
    first.write_bytes(first.read_bytes() + b"chosen")
    assert run(ws, fake_home, "apply", "--yes", *options[:4]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert [c["name"] for c in payload["changes"]] == ["first"]
    assert (dest / "second/SKILL.md").read_bytes() == expected
    assert (dest / "first/SKILL.md").read_bytes() == first.read_bytes()
    route(ws, initial + "[skills.routes.common]\npaused = true\n")
    args = ("--target", "codex", "--skill", "common")
    assert run(ws, fake_home, "apply", "--yes", *args) == 1
    assert "first -> common" in json.loads(capsys.readouterr().out)["error"]
    route(ws, "[skills.routes.common]\npaused = true\n")
    assert run(ws, fake_home, "apply", "--yes", *args) == 0
    assert common.exists() and not (dest / "common/SKILL.md").exists()
    before = load_ledger(ws)
    assert run(ws, fake_home, "apply", "--yes", *args) == 0
    assert before == load_ledger(ws)
    common.write_bytes(common.read_bytes() + b"latest")
    route(ws, "")
    assert run(ws, fake_home, "apply", "--yes", *args) == 0
    assert (dest / "common/SKILL.md").read_bytes() == common.read_bytes()
    assert not plan_workspace(ws, fake_home, targets=("codex",), skill_names=("common",)).changes


@pytest.mark.parametrize(
    "bad",
    [
        '[skills.routes.beta]\nrequires=["alpha"]',
        "[skills.routes.beta]\npaused=true",
        '[skills.routes.beta]\ntargets=["claude"]',
        "",
    ],
)
def test_invalid_chain_fails_before_write(tmp_path, state_dir, fake_home, capsys, bad):
    ws = make_workspace(tmp_path)
    skill(ws, "alpha", deps="requires: [beta]\n")
    if bad:
        skill(ws, "beta")
    route(ws, bad)
    with pytest.raises(DependencyError, match="alpha -> beta"):
        plan_workspace(ws, fake_home, targets=("codex",))
    assert run(ws, fake_home, "doctor", "--skill", "alpha", "--target", "codex") == 1
    assert json.loads(capsys.readouterr().out)["diagnostics"]["skill_dependencies"] == "blocked"
    assert not list(fake_home.iterdir())


def test_targets_override_frontmatter_and_show_origin(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    route(ws, '[skills.routes.release-checklist]\ntargets = ["claude"]\n')
    p = plan_workspace(ws, fake_home, skill_names=("release-checklist",))
    assert not p.conflicts
    assert {c.target for c in p.changes} == {"claude"}
    assert p.routes["claude"]["release-checklist"]["source"] == "workspace route"
    assert "workspace.local.toml" in str(p.provenance)
    apply_plan(p)
    assert not (fake_home / ".agents").exists()


def test_no_rule_or_mcp_drift_in_scoped_ledger(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home)
    before = load_ledger(ws)["targets"]
    (ws / "instructions/global.md").write_text("unselected edit")
    (ws / "mcp/servers.toml").write_text("[servers]\n")
    (ws / "skills/release-checklist/SKILL.md").open("a").write("\nchange")
    p = plan_workspace(ws, fake_home, skill_names=("release-checklist",))
    assert {c.kind for c in p.changes} == {"skill"}
    apply_plan(p)
    after = load_ledger(ws)["targets"]
    for t in before:
        for kind in ("rules", "mcp", "extensions"):
            assert after[t]["locations"][kind] == before[t]["locations"][kind]
    assert {c.kind for c in plan_workspace(ws, fake_home).changes} == {"rules", "mcp"}


def test_pin_digest_is_exact_and_offline(tmp_path, state_dir, fake_home, capsys):
    ws = make_workspace(tmp_path)
    source = skill(ws, "pinned")
    original = source.read_bytes()
    (source.parent / "a").write_bytes(b"crlf\r\n")
    expected = hashlib.sha256()
    for part in (b"SKILL.md", original, b"a", b"crlf\r\n"):
        expected.update(len(part).to_bytes(8, "big") + part)
    assert main(["digest", "pinned", "--workspace", str(ws)]) == 0
    digest = capsys.readouterr().out.strip()
    assert digest == expected.hexdigest()
    rule = f'[skills.routes.pinned]\nversion="1"\nsha256="{digest}"\n'
    route(ws, rule)
    apply_workspace(ws, fake_home)
    live = fake_home / ".agents/skills/pinned/SKILL.md"
    for value in (original + b"x", original.replace(b"version: 1", b"version: 2")):
        source.write_bytes(value)
        with pytest.raises(WorkspaceError, match="digest mismatch"):
            plan_workspace(ws, fake_home)
        assert live.read_bytes() == original
    source.write_bytes(original)
    (source.parent / "a").write_bytes(b"crlf\n")
    with pytest.raises(WorkspaceError, match="digest mismatch"):
        plan_workspace(ws, fake_home)
    (source.parent / "a").write_bytes(b"crlf\r\n")
    assert not plan_workspace(ws, fake_home).changes
    shutil.rmtree(source.parent)
    with pytest.raises(WorkspaceError, match="missing routed"):
        validate_workspace(ws)
    assert live.read_bytes() == original


def test_client_report_is_separate_from_files(tmp_path, state_dir, fake_home, capsys, monkeypatch):
    ws = make_workspace(tmp_path)
    skill(ws, "tested")
    apply_workspace(ws, fake_home, targets=("codex",))
    monkeypatch.setenv("PATH", "")
    args = ["doctor", "--target", "codex", "--skill", "tested"]
    assert run(ws, fake_home, *args) == 0
    payload = json.loads(capsys.readouterr().out)
    result = payload["diagnostics"]["codex"]
    assert result["files"] == "match"
    assert result["client_available"] is False
    assert result["client_loading"]["tested"] == "unknown"
    report = tmp_path / "observation.json"
    digest = payload["routes"]["codex"]["tested"]["sha256"]
    report.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "loaded": [{"target": "codex", "skill": "tested", "sha256": digest}],
            }
        )
    )
    assert run(ws, fake_home, *args, "--load-evidence", str(report)) == 0
    state = json.loads(capsys.readouterr().out)["diagnostics"]["codex"]
    assert state["client_loading"]["tested"] == "reported-loaded"
    (ws / "skills/tested/SKILL.md").open("a").write("changed")
    assert run(ws, fake_home, *args, "--load-evidence", str(report)) == 2
    state = json.loads(capsys.readouterr().out)["diagnostics"]["codex"]
    assert state["client_loading"]["tested"] == "stale"


def test_restore_exact_previous_pin(tmp_path, fake_home, state_dir, capsys):
    ws = make_workspace(tmp_path)
    source = skill(ws, "pinned")
    previous = source.read_bytes()
    live = fake_home / ".agents/skills/pinned/SKILL.md"
    options = {"targets": ("codex",), "skill_names": ("pinned",)}
    for number in ("1", "2", "1"):
        source.write_bytes(previous.replace(b"version: 1", f"version: {number}".encode()))
        assert main(["digest", "pinned", "--workspace", str(ws), "--json"]) == 0
        digest = json.loads(capsys.readouterr().out)["sha256"]
        route(ws, f'[skills.routes.pinned]\nversion="{number}"\nsha256="{digest}"\n')
        preview = plan_workspace(ws, fake_home, **options)
        assert preview.routes["codex"]["pinned"]["version"] == number
        apply_plan(preview)
        assert source.read_bytes() == live.read_bytes()
        assert not plan_workspace(ws, fake_home, **options).changes
    assert live.read_bytes() == previous


def test_missing_command_separate_from_matching_files(
    tmp_path, fake_home, state_dir, capsys, monkeypatch
):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home, targets=("codex",))
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert run(ws, fake_home, "doctor", "--target", "codex") == 0
    info = json.loads(capsys.readouterr().out)["diagnostics"]["codex"]
    assert info["files"] == "match" and info["mcp_commands"]["everything"] == "missing"
