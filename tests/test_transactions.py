"""Protect out-of-scope claims and exercise failure paths with synthetic targets."""

import json
import os
import stat
from pathlib import Path

import pytest
from conftest import apply_workspace, make_workspace, plan_workspace

from skillferry import io_ops
from skillferry.io_ops import ApplyError, apply_plan
from skillferry.planner import build_plan
from skillferry.state import StateError, ledger_file, load_ledger, workspace_id
from skillferry.workspace import WorkspaceError


@pytest.mark.parametrize("mutation", ["remove", "edit"])
@pytest.mark.parametrize("targets", [("codex", "dsh"), ("dsh", "codex")])
def test_partial_dependency_claim(tmp_path, fake_home, state_dir, mutation, targets):
    ws = make_workspace(tmp_path)
    for name in ["consumer", "shared"]:
        location = ws / "skills" / name
        location.mkdir()
        (location / "SKILL.md").write_text(f"---\nname: {name}\ndescription: demo\n---\n")
    (ws / "overlays/target/codex.toml").write_text(
        '[skills.routes.consumer]\nrequires=["shared"]\n'
    )
    resource = ws / "skills/shared/notes"
    resource.write_text("prior")
    apply_workspace(ws, fake_home, targets=targets)
    old = load_ledger(ws)["targets"]["dsh"]
    if mutation == "remove":
        resource.unlink()
    else:
        resource.write_text("new")
    plan = plan_workspace(ws, fake_home, targets=targets, skill_names=("consumer",))
    if mutation == "remove":
        assert not plan.conflicts
        apply_plan(plan)
    else:
        assert any("another owner" in c.reason for c in plan.conflicts)
    assert load_ledger(ws)["targets"]["dsh"] == old
    assert (fake_home / ".agents/skills/shared/notes").read_text() == "prior"
    apply_workspace(ws, fake_home, targets=targets)
    assert not plan_workspace(ws, fake_home, targets=targets).changes


@pytest.mark.parametrize("damage", ["invalid-ledger", "concurrent-edit", "after-write", "ledger"])
def test_rollback_only_undoes_own_writes(tmp_path, fake_home, state_dir, monkeypatch, damage):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home)
    source = ws / "instructions/global.md"
    source.write_bytes(b"replacement\n")
    target = fake_home / ".codex/AGENTS.md"
    if os.name != "nt":
        target.chmod(0o640)
    other = fake_home / ".claude/CLAUDE.md"
    ledger = ledger_file(workspace_id(ws))
    initial = {f: f.read_bytes() for f in (target, other, ledger)}
    real_write = io_ops._atomic_write
    real_save = io_ops.save_ledger

    def fail_save(data, **kwargs):
        if damage == "invalid-ledger":
            ledger.unlink()
            ledger.mkdir()
        elif damage == "concurrent-edit":
            target.write_bytes(target.read_bytes() + b"independent user edit\n")
        elif damage == "ledger":
            real_save(data, **kwargs)
        raise OSError("simulated failure")

    def late_failure(path, data, mode, **kwargs):
        real_write(path, data, mode, **kwargs)
        if path == target and b"replacement" in data:
            raise OSError("simulated failure after replace")

    if damage == "after-write":
        monkeypatch.setattr(io_ops, "_atomic_write", late_failure)
    else:
        monkeypatch.setattr(io_ops, "save_ledger", fail_save)
    incomplete = damage in {"invalid-ledger", "concurrent-edit"}
    with pytest.raises(
        ApplyError, match="rollback incomplete" if incomplete else "rollback verified"
    ) as error:
        apply_workspace(ws, fake_home)
    assert other.read_bytes() == initial[other]
    if damage == "invalid-ledger":
        assert ledger.is_dir() and str(ledger) in str(error.value)
    else:
        assert ledger.read_bytes() == initial[ledger]
    if damage == "concurrent-edit":
        assert target.read_bytes().endswith(b"independent user edit\n")
        assert str(target) in str(error.value)
    else:
        assert target.read_bytes() == initial[target]
        if os.name != "nt":
            assert stat.S_IMODE(target.stat().st_mode) == 0o640


def test_lost_restore_is_reported_and_other_targets_restored(
    tmp_path, fake_home, state_dir, monkeypatch
):
    ws = make_workspace(tmp_path)
    real_restore = io_ops._restore

    def partial(undo):
        if undo.target.name == "CLAUDE.md":
            raise OSError
        real_restore(undo)

    def fail(data, **kwargs):
        raise OSError

    monkeypatch.setattr(io_ops, "save_ledger", fail)
    monkeypatch.setattr(io_ops, "_restore", partial)
    with pytest.raises(ApplyError, match="rollback incomplete.*CLAUDE.md"):
        apply_workspace(ws, fake_home)
    assert [f.name for f in fake_home.rglob("*") if f.is_file()] == ["CLAUDE.md"]
    assert not ledger_file(workspace_id(ws)).exists()


def test_lock_prevents_interleaving(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    plan = plan_workspace(ws, fake_home)
    with io_ops._apply_lock(), pytest.raises(ApplyError, match="active"):
        apply_plan(plan)
    assert not list(fake_home.iterdir())
    apply_plan(plan)


@pytest.mark.parametrize("subject", ["ledger", "source", "new-file", "target", "peer"])
def test_confirmation_rejects_unseen_edits(tmp_path, fake_home, state_dir, subject):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home)
    source = ws / "instructions/global.md"
    source.write_text("first edit")
    dest = fake_home / ".codex/AGENTS.md"
    before = dest.read_bytes()
    plan = plan_workspace(ws, fake_home)
    ledger = ledger_file(workspace_id(ws))
    if subject == "source":
        source.write_text("second edit")
    elif subject == "new-file":
        (ws / "skills/setup-skillferry/new.md").write_text("added")
    elif subject == "target":
        dest.write_bytes(b"user")
        before = b"user"
    elif subject == "peer":
        peer = make_workspace(tmp_path, name="other")
        apply_workspace(peer, tmp_path / "other-home")
    else:
        ledger.write_bytes(ledger.read_bytes() + b" ")
    with pytest.raises(ApplyError, match="re-plan"):
        apply_plan(plan)
    assert dest.read_bytes() == before


def test_first_upgrade_saves_recoverable_v1_ledger(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home, targets=("codex",))
    current = load_ledger(ws)
    ledger = ledger_file(workspace_id(ws))
    locations = current["targets"]["codex"]["locations"]
    old = {key: next(iter(value.values())) for key, value in locations.items()}
    old["rules"] = {"global": {"hash": "unbound"}}
    current.update(schema_version=1, targets={"codex": old})
    original = json.dumps(current).encode()
    ledger.write_bytes(original)
    source = ws / "skills/setup-skillferry/SKILL.md"
    initial = source.read_bytes()
    source.write_bytes(initial + b"new")
    with pytest.raises(WorkspaceError, match="legacy ledger"):
        plan_workspace(ws, fake_home, targets=("codex",), skill_names=("setup-skillferry",))
    plan = plan_workspace(ws, fake_home, targets=("codex",))
    assert any(c.kind == "skill" for c in plan.conflicts)
    assert ledger.read_bytes() == original
    source.write_bytes(initial)
    backup = apply_workspace(ws, fake_home, targets=("codex",))
    record = json.loads((backup / "restore.json").read_bytes())[0]
    assert Path(record["path"]) == ledger
    assert (backup / record["backup"]).read_bytes() == original
    assert load_ledger(ws)["schema_version"] == 2
    ledger.write_bytes((backup / record["backup"]).read_bytes())
    assert ledger.read_bytes() == original
    assert not plan_workspace(ws, fake_home, targets=("codex",)).conflicts


def test_corrupt_ledger_refuses_changes(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home, targets=("codex",))
    ledger = ledger_file(workspace_id(ws))
    data = json.loads(ledger.read_bytes())
    data["targets"]["codex"]["locations"]["skills"] = []
    ledger.write_text(json.dumps(data))
    with pytest.raises(StateError):
        plan_workspace(ws, fake_home)


def test_old_root_does_not_authorize_deletion_at_new_root(tmp_path, fake_home, state_dir):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home)
    prior = fake_home / ".agents/skills/release-checklist/SKILL.md"
    new_home = tmp_path / "separate"
    other = new_home / ".agents/skills/release-checklist/SKILL.md"
    other.parent.mkdir(parents=True)
    other.write_bytes(prior.read_bytes())
    (ws / "workspace.local.toml").write_text("[skills.routes.release-checklist]\npaused=true\n")
    apply_workspace(ws, new_home)
    assert prior.read_bytes() == other.read_bytes()
    apply_workspace(ws, fake_home)
    assert other.exists() and not prior.exists()
    with pytest.raises(WorkspaceError, match="state storage"):
        build_plan(state_dir, home=str(fake_home))


def test_edit_while_reading_restore_data_is_preserved(tmp_path, fake_home, state_dir, monkeypatch):
    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home, targets=("codex",))
    dest = fake_home / ".codex/AGENTS.md"
    (ws / "instructions/global.md").write_text("replacement")
    original_read = Path.read_bytes

    def concurrent_read(path):
        data = original_read(path)
        if path.name == "AGENTS.md" and state_dir in path.parents:
            dest.write_bytes(original_read(dest) + b"late edit")
        return data

    def fail(data, **kwargs):
        monkeypatch.setattr(Path, "read_bytes", concurrent_read)
        raise OSError

    monkeypatch.setattr(io_ops, "save_ledger", fail)
    with pytest.raises(ApplyError, match="rollback incomplete.*AGENTS.md"):
        apply_workspace(ws, fake_home, targets=("codex",))
    assert dest.read_bytes().endswith(b"late edit")


@pytest.mark.skipif(os.name != "nt", reason="Windows backup access controls")
def test_windows_backup_grants_current_user_only(tmp_path, fake_home, state_dir, monkeypatch):
    from conftest import REPO_ROOT

    monkeypatch.syspath_prepend(str(REPO_ROOT / "scripts"))
    from accept_distribution import check_backup

    ws = make_workspace(tmp_path)
    apply_workspace(ws, fake_home)
    (ws / "instructions/global.md").write_text("updated")
    backup = apply_workspace(ws, fake_home)
    check_backup(backup)
