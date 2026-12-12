"""Public behavior expected of both opt-in clients. All homes are synthetic."""

import json
from pathlib import Path

import pytest
from conftest import (
    apply_workspace,
    make_junction,
    make_symlink_or_skip,
    make_workspace,
    plan_workspace,
)

from skillferry import io_ops
from skillferry.adapters.registry import ADAPTERS
from skillferry.cli import main
from skillferry.io_ops import ApplyError, apply_plan
from skillferry.state import load_ledger
from skillferry.targets import DEFAULT_TARGETS, SUPPORTED_TARGETS
from skillferry.workspace import WorkspaceError

SKILL = "release-checklist"
NEW = ("antigravity", "zcode")
PRIVATE = {"antigravity": ".gemini/config/skills", "zcode": ".zcode/skills"}
ALL = ("codex", "claude", "dsh", *NEW)


def options(*targets):
    return {"targets": targets, "skill_names": (SKILL,)}


def put(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(data, encoding="utf-8")
    return path


def files(*roots):
    return {
        p: (p.read_bytes(), p.stat().st_mode)
        for root in roots
        for p in root.rglob("*")
        if p.is_file()
    }


def configure(ws, content):
    return put(ws / "workspace.local.toml", content)


def test_opt_in_and_manifest_precedence(tmp_path, fake_home, state_dir):
    assert tuple(ADAPTERS) == SUPPORTED_TARGETS == ALL
    assert DEFAULT_TARGETS == ALL[:3]
    ws = make_workspace(tmp_path)
    configure(ws, '[skills.routes.release-checklist]\ntargets=["antigravity"]')
    before = plan_workspace(ws, fake_home)
    assert before.targets == DEFAULT_TARGETS
    assert all(c.target not in NEW for c in before.changes)
    apply_plan(before)
    assert not (fake_home / ".gemini").exists() and not (fake_home / ".zcode").exists()
    manifest = ws / "workspace.toml"
    put(manifest, 'sync_targets = ["zcode", "antigravity"]\n' + manifest.read_text())
    assert plan_workspace(ws, fake_home).targets == NEW[::-1]
    explicit = plan_workspace(ws, fake_home, targets=("claude",))
    assert explicit.targets == ("claude",)
    assert set(explicit.homes) == {"claude"}
    configure(ws, 'sync_targets = ["zcode"]')
    with pytest.raises(WorkspaceError, match="unsupported keys"):
        plan_workspace(ws, fake_home)


@pytest.mark.parametrize("selection", ["[]", '["unknown"]', '["zcode", "zcode"]', '"zcode"'])
def test_bad_selection_never_expands(tmp_path, fake_home, state_dir, selection):
    ws = make_workspace(tmp_path)
    manifest = ws / "workspace.toml"
    put(manifest, f"sync_targets = {selection}\n" + manifest.read_text())
    with pytest.raises(WorkspaceError, match="sync_targets"):
        apply_workspace(ws, fake_home)
    assert not list(fake_home.iterdir())


@pytest.mark.parametrize("order", [ALL, ALL[::-1]])
def test_five_clients_two_copies(tmp_path, fake_home, state_dir, order):
    ws = make_workspace(tmp_path)
    plan = plan_workspace(ws, fake_home, **options(*order))
    assert not plan.conflicts
    assert all(plan.routes[t][SKILL]["directory"] == "shared" for t in NEW)
    assert all(not plan.routes[t][SKILL]["files_match"] for t in NEW)
    apply_plan(plan)
    assert {
        p.parent.parent.relative_to(fake_home).as_posix() for p in fake_home.rglob("SKILL.md")
    } == {".agents/skills", ".claude/skills"}
    assert not list(fake_home.rglob("skills.json"))
    assert not plan_workspace(ws, fake_home, **options(*ALL)).changes
    assert set(load_ledger(ws)["targets"]) == set(DEFAULT_TARGETS)
    source = ws / "skills" / SKILL / "SKILL.md"
    put(source, source.read_text() + "\nUpdated\n")
    again = plan_workspace(ws, fake_home, **options(*order))
    assert len(again.changes) == 2 and not again.conflicts
    apply_plan(again)
    assert not plan_workspace(ws, fake_home, **options(*ALL)).changes


@pytest.mark.parametrize("target", NEW)
def test_matching_shared_copy_is_borrowed(tmp_path, fake_home, state_dir, target):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home, **options("codex"))
    shared = fake_home / ".agents/skills" / SKILL / "SKILL.md"
    before = files(fake_home)
    plan = plan_workspace(ws, fake_home, **options(target))
    assert plan.routes[target][SKILL]["ownership"] == "external"
    assert not plan.changes and not plan.conflicts and not plan.ledger_changed
    prior = files(state_dir)
    apply_plan(plan)
    assert files(fake_home) == before and files(state_dir) == prior
    original = shared.read_bytes()
    shared.write_bytes(original + b"manual edit")
    conflict = plan_workspace(ws, fake_home, **options(target))
    assert conflict.conflicts and not conflict.applies[target].copies
    shared.write_bytes(original)
    configure(ws, f"[skills.routes.{SKILL}]\npaused = true\n")
    paused = plan_workspace(ws, fake_home, **options(target))
    assert any("remain visible" in note for note in paused.warnings)
    apply_plan(paused)
    assert files(fake_home) == before
    apply_workspace(ws, fake_home, **options("codex"))
    assert not shared.exists()
    configure(ws, "")
    apply_workspace(ws, fake_home, **options(target))
    private = fake_home / PRIVATE[target] / SKILL / "SKILL.md"
    assert private.is_file() and not shared.exists()
    apply_workspace(ws, fake_home, **options("codex"))
    plan = plan_workspace(ws, fake_home, **options(target))
    assert plan.routes[target][SKILL]["possible_shadow"]
    assert any("priority" in note for note in plan.warnings) == (target == "antigravity")
    assert plan.routes[target][SKILL]["directory"] == "target-specific"


@pytest.mark.parametrize("target", NEW)
def test_explicit_copy_and_shared_race(tmp_path, fake_home, state_dir, target):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home, **options("codex"))
    plan = plan_workspace(ws, fake_home, **options(target))
    shared = fake_home / ".agents/skills" / SKILL
    put(shared / "added", "extra")
    with pytest.raises(ApplyError, match="directory changed"):
        apply_plan(plan)
    assert plan_workspace(ws, fake_home, **options(target)).conflicts
    configure(ws, f'[skills]\n{target}_mode = "copy"')
    apply_workspace(ws, fake_home, **options(target))
    assert (fake_home / PRIVATE[target] / SKILL / "SKILL.md").is_file()
    assert (shared / "added").read_text() == "extra"


@pytest.mark.parametrize("name", NEW)
def test_custom_cli_directories_and_discovery(
    tmp_path, fake_home, state_dir, name, capsys, monkeypatch
):
    ws = tmp_path / "workspace"
    assert main(["init", str(ws)]) == 0
    capsys.readouterr()
    put(ws / "skills/try-this/SKILL.md", "---\nname: try-this\ndescription: Test\n---\nRead me\n")
    custom = fake_home / "custom config"
    args = [
        "--workspace",
        str(ws),
        "--target",
        name,
        "--home",
        str(fake_home),
        f"--{name}-home",
        str(custom),
        "--json",
    ]
    assert main(["apply", "--yes", *args]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["targets"] == [name]
    assert (custom / "AGENTS.md").is_file()
    assert (custom / "skills/try-this/SKILL.md").is_file()
    assert not (fake_home / PRIVATE[name]).exists()
    cli = "agy" if name == "antigravity" else "zcode"
    monkeypatch.setattr("shutil.which", lambda s: "/bin/tool" if s == cli else None)
    monkeypatch.setattr("skillferry.diagnostics.desktop_status", lambda s: "detected")
    assert main(["doctor", *args]) == 0
    metadata = json.loads(capsys.readouterr().out)
    state = metadata["diagnostics"][name]
    assert state["desktop"] == "detected"
    assert state["cli_command"] == cli and state["client_available"]
    assert metadata["binaries"][name]["path"] == "/bin/tool"
    assert state["client_loading"]["try-this"] == "unknown"
    assert main(["digest", "try-this", "--target", name, "--workspace", str(ws)]) == 0
    assert capsys.readouterr().out.strip() == metadata["routes"][name]["try-this"]["sha256"]


AG = options("antigravity")
REF = '[skills]\nantigravity_mode = "reference"\n'
COPY = '[skills]\nantigravity_mode = "copy"\n'


def manifest(home):
    return home / ".gemini/config/skills.json"


def test_reference_scoping_and_preservation(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    configure(ws, REF)
    source = ws / "skills" / SKILL
    keep = {"path": "trusted", "include_only": ["other"]}
    doc = {"entries": [keep], "exclude": ["skip"], "inherits": [{"path": "managed-elsewhere"}]}
    path = put(manifest(fake_home), json.dumps(doc))
    original = files(ws)
    p = plan_workspace(ws, fake_home, **AG)
    assert p.routes["antigravity"][SKILL]["directory"] == "reference"
    assert [c.name for c in p.changes] == [SKILL]
    assert p.grades[0].grade == "translated"
    apply_plan(p)
    assert json.loads(path.read_bytes()) == {**doc, "entries": [keep, {"path": str(source)}]}
    assert not list(fake_home.rglob("SKILL.md")) and files(ws) == original
    assert not plan_workspace(ws, fake_home, **AG).changes
    second = "setup-skillferry"
    apply_workspace(ws, fake_home, **{"targets": ("antigravity",), "skill_names": (second,)})
    assert len(json.loads(path.read_bytes())["entries"]) == 3
    configure(ws, REF + f"[skills.routes.{SKILL}]\npaused=true\n")
    apply_workspace(ws, fake_home, **AG)
    after = json.loads(path.read_bytes())
    assert after == {**doc, "entries": [keep, {"path": str(ws / "skills" / second)}]}
    assert source.is_dir()
    assert not plan_workspace(ws, fake_home, **AG).changes


def test_reference_dependency_and_pin(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    configure(ws, REF + f'[skills.routes.{SKILL}]\nrequires=["setup-skillferry"]\n')
    apply_workspace(ws, fake_home, **AG)
    entries = json.loads(manifest(fake_home).read_bytes())["entries"]
    assert {Path(item["path"]).name for item in entries} == {SKILL, "setup-skillferry"}
    configure(ws, REF + f'[skills.routes.{SKILL}]\nversion="0.1.0"\nsha256="{"0" * 64}"\n')
    with pytest.raises(WorkspaceError, match="pinned Skill requires copy"):
        plan_workspace(ws, fake_home, **AG)


@pytest.mark.parametrize("first,second", [(REF, COPY), (COPY, REF)])
def test_switch_mode_is_one_transaction(first, second, tmp_path, state_dir, fake_home, monkeypatch):
    ws = make_workspace(tmp_path)
    configure(ws, first)
    apply_workspace(ws, fake_home, **AG)
    configure(ws, second)
    source = ws / "skills" / SKILL / "SKILL.md"
    private = fake_home / PRIVATE["antigravity"] / SKILL / "SKILL.md"
    before = files(fake_home, ws, state_dir / "workspaces")
    proposal = plan_workspace(ws, fake_home, **AG)
    assert not proposal.conflicts
    assert manifest(fake_home) in {Path(c.path) for c in proposal.changes}
    with monkeypatch.context() as m:

        def fail(*a, **k):
            raise OSError

        m.setattr(io_ops, "save_ledger", fail)
        with pytest.raises(ApplyError, match="rollback verified"):
            apply_plan(proposal)
    assert files(fake_home, ws, state_dir / "workspaces") == before
    apply_workspace(ws, fake_home, **AG)
    assert private.exists() is (second == COPY)
    assert source.exists()
    assert bool(json.loads(manifest(fake_home).read_bytes())["entries"]) is (second == REF)
    assert not plan_workspace(ws, fake_home, **AG).changes


@pytest.mark.parametrize("addition", ["__pycache__/file.pyc", ".env", "new.md"])
def test_reference_folder_rechecked(tmp_path, state_dir, fake_home, addition):
    ws = make_workspace(tmp_path)
    configure(ws, REF)
    folder = ws / "skills" / SKILL
    plan = plan_workspace(ws, fake_home, **AG)
    path = put(folder / addition, "fixture")
    with pytest.raises(ApplyError, match="directory changed"):
        apply_plan(plan)
    assert not manifest(fake_home).exists()
    if addition.startswith("__"):
        assert plan_workspace(ws, fake_home, **AG).conflicts
    elif addition == ".env":
        with pytest.raises(WorkspaceError, match="private"):
            plan_workspace(ws, fake_home, **AG)
    path.unlink()


def test_reference_refuses_excluded_files_after_apply(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    configure(ws, REF)
    apply_workspace(ws, fake_home, **AG)
    before = files(fake_home)
    put(ws / "skills" / SKILL / ".git/config", "runtime")
    assert plan_workspace(ws, fake_home, **AG).conflicts
    make_symlink_or_skip(ws / "skills" / SKILL / "pointer", ws / "workspace.toml")
    with pytest.raises(WorkspaceError, match="symlink"):
        plan_workspace(ws, fake_home, **AG)
    assert files(fake_home) == before


@pytest.mark.parametrize("damage", ["edit", "duplicate", "alias", "delete"])
def test_reference_owner_disputes(damage, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    configure(ws, REF)
    apply_workspace(ws, fake_home, **AG)
    path = manifest(fake_home)
    doc = json.loads(path.read_bytes())
    if damage == "edit":
        doc["entries"][0]["exclude"] = ["test"]
    elif damage == "duplicate":
        doc["entries"].append(doc["entries"][0])
    elif damage == "alias":
        doc["entries"].append({"path": str(ws / "skills" / SKILL / "SKILL.md")})
    else:
        doc["entries"].clear()
    put(path, json.dumps(doc))
    configure(ws, COPY)
    before = files(fake_home)
    assert plan_workspace(ws, fake_home, **AG).conflicts
    assert files(fake_home) == before


def test_reference_does_not_adopt_foreign_entries(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    configure(ws, REF)
    path = manifest(fake_home)
    for doc in [
        {"entries": [{"path": str(ws / "skills" / SKILL)}]},
        {"entries": [{"path": "foreign/" + SKILL}]},
        {"entries": [{"path": str(ws / "skills" / SKILL / "SKILL.md")}]},
        {"entries": [{"path": "trusted", "include_only": "broken"}]},
        {"inherits": "invalid"},
        {"entries": "invalid"},
        {"entries": [False]},
        {"exclude": [SKILL]},
    ]:
        put(path, json.dumps(doc))
        assert plan_workspace(ws, fake_home, **AG).conflicts
    path.unlink()
    put(fake_home / PRIVATE["antigravity"] / SKILL / "SKILL.md", "custom")
    assert plan_workspace(ws, fake_home, **AG).conflicts


@pytest.mark.parametrize("native", [{}, {"mcp": {}}, {"mcp": {"servers": {}}}])
def test_first_zcode_server_cannot_mask_others(native, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    primary = put(fake_home / ".zcode/cli/config.json", json.dumps(native))
    secondary = put(
        fake_home / ".agents/mcp.json", '{"mcpServers":{"existing":{"command":"task"}}}'
    )
    before = files(fake_home)
    args = {"targets": ("codex", "zcode"), "resolutions": {"mcp:zcode:fallback": "overwrite"}}
    plan = plan_workspace(ws, fake_home, **args)
    assert any(c.resolution_id == "mcp:zcode:fallback" for c in plan.conflicts)
    with pytest.raises(ApplyError):
        apply_plan(plan)
    assert files(fake_home) == before
    put(secondary, '{"mcpServers":{}}')
    plan = plan_workspace(ws, fake_home, **args)
    put(secondary, '{"mcpServers":{"everything":{"command":"other"}}}')
    with pytest.raises(ApplyError, match="changed"):
        apply_plan(plan)
    assert json.loads(primary.read_bytes()) == native
    apply_workspace(ws, fake_home, **options("zcode"))
    assert json.loads(primary.read_bytes()) == native


def test_last_native_removal_cannot_activate_fallback(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    args = {"targets": ("zcode",)}
    apply_workspace(ws, fake_home, **args)
    put(fake_home / ".agents/mcp.json", '{"mcpServers":{"dormant":{"command":"sample"}}}')
    before = files(fake_home)
    put(ws / "mcp/servers.toml", "[servers]\n")
    result = plan_workspace(ws, fake_home, **args)
    assert [c.resolution_id for c in result.conflicts] == ["mcp:zcode:fallback"]
    assert files(fake_home) == before
    put(ws / "mcp/servers.toml", '[servers.new]\ncommand="test"\n')
    apply_workspace(ws, fake_home, **args)
    body = json.loads((fake_home / ".zcode/cli/config.json").read_bytes())
    assert body["mcp"]["servers"] == {"new": {"command": "test"}}


@pytest.mark.parametrize("target", NEW)
def test_nested_config_and_disabled_services(target, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    args = {"targets": (target,)}
    toggle, value = ("enabled", False) if target == "zcode" else ("disabled", True)
    extra = {"extra": [1, None, "set"]}
    server = {
        "command": "npx",
        "args": ["-y", "@modelcontextprotocol/server-everything"],
        toggle: value,
        "extra": 42,
    }
    table = {"everything": server, "external": {"url": "https://example.invalid"}}
    document = {"sibling": extra}
    if target == "zcode":
        document["mcp"] = {"servers": table, "other": extra}
        config = fake_home / ".zcode/cli/config.json"
    else:
        document["mcpServers"] = table
        config = fake_home / ".gemini/config/mcp_config.json"
    put(config, json.dumps(document))
    plan = plan_workspace(ws, fake_home, **args)
    assert any("disabled" in w for w in plan.warnings)
    apply_plan(plan)
    put(ws / "mcp/servers.toml", '[servers.everything]\ncommand="replacement"\n')
    apply_workspace(ws, fake_home, **args)
    server["command"] = "replacement"
    del server["args"]
    assert json.loads(config.read_bytes()) == document
    assert not plan_workspace(ws, fake_home, **args).changes
    put(ws / "mcp/servers.toml", "[servers]\n")
    assert plan_workspace(ws, fake_home, **args).conflicts
    assert json.loads(config.read_bytes()) == document


@pytest.mark.parametrize(
    "target,config",
    [("antigravity", ".gemini/config/mcp_config.json"), ("zcode", ".zcode/cli/config.json")],
)
@pytest.mark.parametrize(
    "bad",
    [
        '{"x":1,"x":2}',
        '{"x":NaN}',
        '{"mcp":null,"mcpServers":null}',
        "[]",
        '{"private-field":"redacted-fixture"',
    ],
)
def test_ambiguous_settings_fail_closed(target, config, bad, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    path = put(fake_home / config, bad)
    result = plan_workspace(ws, fake_home, targets=(target,))
    assert result.conflicts and "redacted-fixture" not in str(result.public_dict())
    assert path.read_text() == bad


@pytest.mark.parametrize("target", NEW)
def test_unsupported_transport_and_include_fallback(target, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    put(ws / "mcp/servers.toml", '[servers.remote]\ncommand="manual"\ntransport="http"\n')
    put(ws / "instructions/global.md", "Inline this policy.\n")
    configure(ws, '[instructions]\nstrategy="include"\n')
    plan = plan_workspace(ws, fake_home, targets=(target,))
    assert any(g.kind == "mcp" and g.grade == "manual" for g in plan.grades)
    assert any(g.kind == "rules" and g.grade == "degraded" for g in plan.grades)
    apply_plan(plan)
    rules = (fake_home / PRIVATE[target]).parent / "AGENTS.md"
    assert "Inline this policy." in rules.read_text() and str(ws) not in rules.read_text()


@pytest.mark.parametrize("target,dir_name", [("antigravity", ".gemini"), ("zcode", ".zcode/cli")])
def test_unsafe_parent_does_not_affect_original_clients(
    target, dir_name, tmp_path, fake_home, state_dir
):
    ws = make_workspace(tmp_path)
    outside = tmp_path / "untouched"
    outside.mkdir()
    link = fake_home / dir_name
    link.parent.mkdir(exist_ok=True)
    make_symlink_or_skip(link, outside, target_is_directory=True)
    apply_workspace(ws, fake_home)
    with pytest.raises(ValueError, match="link|junction"):
        apply_workspace(ws, fake_home, targets=(target,))
    assert not list(outside.iterdir())


def test_private_client_trees_omitted_in_export(tmp_path, fake_home, state_dir):
    from skillferry.transfer import export_workspace

    ws = make_workspace(tmp_path)
    for name in (".agents", ".gemini", ".zcode", ".antigravity"):
        put(ws / name / "settings.json", "unpublished")
    dest = tmp_path / "public"
    export_workspace(ws, dest, [])
    assert not list(dest.rglob("settings.json"))


@pytest.mark.parametrize("target", NEW)
def test_old_workspace_filter_is_not_an_opt_in(target, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    configure(ws, '[skills]\ndefault_targets=["codex","claude","dsh"]')
    opts = {"targets": (target,), "skill_names": ("setup-skillferry",)}
    plan = plan_workspace(ws, fake_home, **opts)
    assert not plan.changes and not plan.ledger_changed
    assert any("excluded by its workspace default" in note for note in plan.warnings)
    configure(ws, f'[skills.routes.setup-skillferry]\ntargets=["{target}"]')
    apply_workspace(ws, fake_home, **opts)
    assert (fake_home / PRIVATE[target] / "setup-skillferry/SKILL.md").is_file()


def test_manifest_exclusions_are_literal(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    path = put(manifest(fake_home), json.dumps({"exclude": [SKILL]}))
    apply_workspace(ws, fake_home, **options("codex"))
    plan = plan_workspace(ws, fake_home, **AG)
    assert any("excludes" in warning for warning in plan.warnings)
    assert not plan.changes and not plan.ledger_changed
    configure(ws, REF)
    assert plan_workspace(ws, fake_home, **AG).conflicts
    put(path, json.dumps({"exclude": ["release-*"]}))
    apply_workspace(ws, fake_home, **AG)
    assert json.loads(path.read_bytes())["exclude"] == ["release-*"]


@pytest.mark.parametrize("target", NEW)
def test_borrower_cannot_write_into_another_root(target, tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    for root in [fake_home / ".agents", fake_home / ".codex/sub", state_dir, ws / "input"]:
        overrides = {target + "_home": str(root)}
        with pytest.raises(WorkspaceError, match="separate client directory"):
            apply_workspace(ws, fake_home, **options(target), **overrides)
    with pytest.raises(WorkspaceError, match="separate client directory"):
        apply_workspace(ws, fake_home, **options(*NEW), antigravity_home=str(fake_home / ".zcode"))
    assert not list(fake_home.iterdir())


def test_isolated_target_does_not_access_other_config(tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    for entry in (".codex", ".claude", ".dsh", ".gemini"):
        make_symlink_or_skip(fake_home / entry, outside, target_is_directory=True)
    apply_workspace(ws, fake_home, **options("zcode"))
    assert not list(outside.iterdir())
    link = tmp_path / "redirect"
    make_symlink_or_skip(link, outside, target_is_directory=True)
    with pytest.raises(ValueError, match="link|junction"):
        apply_workspace(ws, fake_home, **options("zcode"), zcode_home=str(link / "config"))
    assert not list(outside.iterdir())


@pytest.mark.parametrize("target, directory", [("antigravity", ".gemini"), ("zcode", ".zcode")])
def test_windows_junction_install(target, directory, tmp_path, state_dir, fake_home):
    ws = make_workspace(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    make_junction(fake_home / directory, outside)
    with pytest.raises(ValueError, match="junction"):
        apply_workspace(ws, fake_home, **options(target))
    assert not list(outside.iterdir())


def test_only_shared_skills_no_state_or_writes(tmp_path, fake_home, state_dir, capsys):
    import shutil

    ws = make_workspace(tmp_path)
    shutil.copytree(ws / "skills", fake_home / ".agents/skills")
    args = [
        "apply",
        "--yes",
        "--json",
        "--workspace",
        str(ws),
        "--home",
        str(fake_home),
        "--target",
        "antigravity",
        "--target",
        "zcode",
        "--skill",
        SKILL,
        "--skill",
        "setup-skillferry",
    ]
    before = files(fake_home)
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert not result["applied"] and not result["ledger_changed"]
    assert files(fake_home) == before
    assert not state_dir.exists() and sorted(fake_home.iterdir()) == [fake_home / ".agents"]


def test_private_to_shared_withdrawal_is_scoped(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    configure(ws, COPY)
    apply_workspace(ws, fake_home, **options(*ALL))
    ag = fake_home / PRIVATE["antigravity"] / SKILL / "SKILL.md"
    shared = fake_home / ".agents/skills" / SKILL / "SKILL.md"
    assert shared.is_file() and ag.is_file()
    configure(ws, f"[skills.routes.{SKILL}]\npaused = true\n")
    apply_workspace(ws, fake_home, **AG)
    assert not ag.exists() and shared.is_file()
    configure(ws, "")
    preview = plan_workspace(ws, fake_home, **AG)
    assert preview.routes["antigravity"][SKILL]["ownership"] == "external"
    assert not preview.changes and not preview.ledger_changed
    overlay = ws / "overlays/target/codex.toml"
    for target in ("codex", "dsh"):
        put(overlay.with_name(f"{target}.toml"), f"[skills.routes.{SKILL}]\npaused=true\n")
    change = plan_workspace(ws, fake_home, **options("antigravity", "dsh", "codex"))
    assert any(c.action == "delete" and Path(c.path) == shared for c in change.changes)
    assert any(c.action == "create" and Path(c.path) == ag for c in change.changes)
    apply_plan(change)
    assert ag.is_file() and not shared.exists()


def test_other_workspace_cannot_claim_a_reference(tmp_path, fake_home, state_dir):
    first, second = make_workspace(tmp_path), make_workspace(tmp_path, name="other")
    configure(first, REF)
    configure(second, REF)
    apply_workspace(first, fake_home, **AG)
    before = files(fake_home)
    plan = plan_workspace(second, fake_home, **AG)
    assert any("ambiguous" in c.reason for c in plan.conflicts)
    with pytest.raises(ApplyError):
        apply_plan(plan)
    assert files(fake_home) == before


@pytest.mark.parametrize("target", NEW)
def test_no_stdio_takeover_of_remote_entry(target, tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    servers = {"everything": {"command": "old", "serverUrl": "https://example.invalid"}}
    if target == "antigravity":
        path = fake_home / ".gemini/config/mcp_config.json"
        document = {"mcpServers": servers}
    else:
        path = fake_home / ".zcode/cli/config.json"
        document = {"mcp": {"servers": servers}}
    put(path, json.dumps(document))
    result = plan_workspace(
        ws,
        fake_home,
        targets=(target,),
        resolutions={f"mcp:{target}:everything": "overwrite"},
    )
    assert any("stdio" in c.reason for c in result.conflicts)
    assert json.loads(path.read_bytes()) == document
