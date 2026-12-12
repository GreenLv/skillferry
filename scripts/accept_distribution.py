#!/usr/bin/env python3
"""Check an exact package in a fresh environment and a synthetic home."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import venv
from pathlib import Path

from distributions import ROOT, head, inspect_pair, require


def now():
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def check_backup(directory: Path) -> None:
    manifest = json.loads((directory / "restore.json").read_bytes())
    backups = [directory / e["backup"] for e in manifest if e["backup"] is not None]
    require(backups and all(p.is_file() for p in backups), "missing backup")
    if os.name != "nt":
        require(all(stat.S_IMODE(p.stat().st_mode) == 0o600 for p in backups), "backup mode")
        return
    # Use the .NET Framework ACL reader bundled with Windows PowerShell.
    # Module search paths inherited from another shell can shadow Get-Acl.
    script = """
    $ErrorActionPreference = 'Stop'
    $sid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
    $root = [System.IO.DirectoryInfo]::new($env:CHECK_BACKUP)
    if (!$root.GetAccessControl().AreAccessRulesProtected) {exit 4}
    $items = $root.GetFileSystemInfos('*', [System.IO.SearchOption]::AllDirectories)
    if (!$items.Count) {exit 1}
    foreach ($file in (@($root) + $items)) {
        $acl = $file.GetAccessControl()
        $rules = $acl.GetAccessRules($true, $true, [System.Security.Principal.SecurityIdentifier])
        if (!$rules.Count) {exit 2}
        foreach ($rule in $rules) {
            if ($rule.IdentityReference.Value -cne $sid.Value) {exit 3}
            if ($rule.AccessControlType -ne 'Allow') {exit 5}
            if (!([int]$rule.FileSystemRights -band 1)) {exit 6}
        }
    }
    """
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
        env=dict(os.environ, CHECK_BACKUP=str(directory)),
        check=True,
    )


def exercise(artifact: Path, info: dict, directory: Path) -> list[str]:
    env_dir = directory / "env"
    venv.EnvBuilder(with_pip=True).create(env_dir)
    scripts = env_dir / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")
    command = scripts / ("skillferry.exe" if os.name == "nt" else "skillferry")
    subprocess.run(
        [
            str(python),
            "-I",
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-cache-dir",
            "--quiet",
            str(artifact),
        ],
        cwd=directory,
        check=True,
    )
    home = directory / "test home"
    state = directory / "state"
    home.mkdir()
    ws = directory / "demo workspace"
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper() in {"SYSTEMROOT", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "TMPDIR"}
    }
    env.update(
        PYTHONUTF8="1", HOME=str(home), USERPROFILE=str(home), SKILLFERRY_STATE_DIR=str(state)
    )
    check = (
        "import importlib.resources,json,skillferry;"
        "p=importlib.resources.files(skillferry).joinpath('_source.json');"
        "print(json.loads(p.read_bytes())['commit'])"
    )
    installed = subprocess.check_output([str(python), "-I", "-c", check], env=env, cwd=directory)
    require(installed.decode().strip() == info["commit"], "installed package has wrong origin")

    def run(*args, code=0):
        result = subprocess.run(
            [str(command), *map(str, args)],
            cwd=directory,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        require(result.returncode == code, f"{args[0]} exited {result.returncode}, expected {code}")
        return json.loads(result.stdout) if "--json" in args else result.stdout

    def sync(name, *args, **kwargs):
        return run(name, "--workspace", ws, "--home", home, "--json", *args, **kwargs)

    require(run("--version").strip() == info["version"], "installed CLI version")
    run("init", ws)
    fresh = sync("apply", "--yes")
    original_targets = ["codex", "claude", "dsh"]
    require(not fresh["conflicts"] and fresh["targets"] == original_targets, "fresh apply")
    require(not sync("apply", "--yes")["applied"], "repeat apply")
    shutil.copytree(ROOT / "examples/starter-workspace", ws, dirs_exist_ok=True)
    # Keep the same rules source and verify non-ASCII content and CRLF bytes.
    (ws / "instructions/global.md").write_bytes("Shared rules ✓\r\n".encode())
    require(sync("plan")["changes"], "expected drift")
    sync("doctor", code=2)
    require(sync("apply", "--yes")["applied"], "expected update")
    require(not sync("doctor", "--strict")["changes"], "strict doctor")
    require(not sync("status")["changes"], "status drift")
    require(not sync("apply", "--yes")["applied"], "unexpected repeat writes")
    for rel in (".codex/config.toml", ".claude.json", ".dsh/profiles/web/cordis.patch.yml"):
        require("everything" in (home / rel).read_text(encoding="utf-8"), "missing MCP declaration")
    for rel in (".codex/AGENTS.md", ".claude/CLAUDE.md", ".dsh/AGENTS.md"):
        require("✓".encode() in (home / rel).read_bytes(), "lost Unicode instructions")
    more = ["antigravity", "zcode"]
    clients = original_targets + more
    all_args = [item for name in clients for item in ("--target", name)]
    new_args = [item for name in more for item in ("--target", name)]
    ag, zcode = home / ".gemini/config", home / ".zcode"
    require(not ag.parent.exists() and not zcode.exists(), "unexpected opt-in")
    skill = "release-checklist"
    opts = ("--skill", skill)
    borrowed = sync("apply", "--yes", *new_args, *opts)
    require(not borrowed["applied"] and not borrowed["ledger_changed"], "unexpected ownership")
    for name in more:
        require(borrowed["routes"][name][skill]["directory"] == "shared", "shared discovery")
    for config in (ag / "mcp_config.json", zcode / "cli/config.json"):
        config.parent.mkdir(parents=True)
        config.write_text('{"keep": true}', encoding="utf-8")
    result = sync("apply", "--yes", *all_args)
    require(result["applied"] and result["targets"] == clients, "five-target install")
    for client in (ag, zcode):
        require("✓".encode() in (client / "AGENTS.md").read_bytes(), "lost Unicode rules")
        require(not (client / "skills").exists(), "unneeded private copy")
    manifest = ag / "skills.json"
    require(not manifest.exists(), "unexpected Skill reference")
    first = json.loads((ag / "mcp_config.json").read_bytes())
    second = json.loads((zcode / "cli/config.json").read_bytes())
    require(first["keep"] and second["keep"], "unrelated setting lost")
    for servers in (first["mcpServers"], second["mcp"]["servers"]):
        require(servers["everything"]["command"] == "npx", "missing stdio server")
    require(not sync("doctor", "--strict", *all_args)["changes"], "five-target doctor")
    require(not sync("apply", "--yes", *all_args)["applied"], "unexpected five-target writes")
    local = ws / "workspace.local.toml"
    local.write_text(
        '[skills]\nantigravity_mode="reference"\nzcode_mode="copy"\n', encoding="utf-8"
    )
    sync("apply", "--yes", *new_args, *opts)
    entries = json.loads(manifest.read_bytes())["entries"]
    source = (ws / "skills" / skill).resolve()
    require(entries == [{"path": str(source)}], "wrong reference scope")
    require((zcode / "skills" / skill / "SKILL.md").is_file(), "ZCode copy missing")
    local.write_text('[skills]\nantigravity_mode="copy"\n', encoding="utf-8")
    sync("apply", "--yes", *new_args, *opts)
    require(not json.loads(manifest.read_bytes())["entries"], "stale reference")
    private = ag / "skills" / skill / "SKILL.md"
    require(private.read_bytes() == (source / "SKILL.md").read_bytes(), "wrong copy")
    require(not sync("apply", "--yes", *new_args, *opts)["applied"], "mode switch drift")
    (ws / "workspace.local.toml").write_text(
        '[skills.routes.release-checklist]\ntargets=["dsh"]\n', encoding="utf-8"
    )
    sync("apply", "--yes", *opts)
    live = home / ".agents/skills/release-checklist/SKILL.md"
    require(
        live.is_file() and not (home / ".claude/skills/release-checklist/SKILL.md").exists(),
        "shared Skill ownership",
    )
    original = live.read_bytes()
    live.write_bytes(original + b"manual change")
    sync("doctor", *opts, code=3)
    sync("apply", "--yes", *opts, code=3)
    require(live.read_bytes() == original + b"manual change", "conflict changed a file")
    live.write_bytes(original)
    sync("doctor", *opts)
    run("import", "--from", "claude", "--output", directory / "draft", "--home", home, "--json")
    share = directory / "share"
    run("export", share, "--workspace", ws)
    require(not (share / "workspace.local.toml").exists(), "private settings exported")
    manifests = list(state.rglob("restore.json"))
    require(len(manifests) >= 3, "missing restore manifests")
    for manifest in manifests:
        if any(e["backup"] for e in json.loads(manifest.read_bytes())):
            check_backup(manifest.parent)
    return [
        "clean-install",
        "source-identity",
        "repeat-apply",
        "three-targets",
        "default-scope",
        "five-targets",
        "borrowed-skill",
        "native-json",
        "reference-switch",
        "unicode",
        "shared-skill",
        "conflict-preservation",
        "import-export",
        "backup-permissions",
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--kind", choices=["wheel", "sdist"], default="wheel")
    parser.add_argument("--wheel", required=True)
    parser.add_argument("--sdist", required=True)
    parser.add_argument("--size", type=int, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    start = now()
    require(head() == args.commit, "acceptance checkout differs from candidate")
    pair = inspect_pair(
        args.folder, args.commit, digests={"wheel": args.wheel, "sdist": args.sdist}
    )
    package = pair[args.kind]
    require(package["size"] == args.size, "package size mismatch")
    received = now()
    print("Verified package", package["name"], package["sha256"], args.commit, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        checks = exercise((args.folder / package["name"]).resolve(), pair, Path(tmp))
    require(not Path(tmp).exists(), "test directory left behind")
    report = {
        "version": pair["version"],
        "commit": pair["commit"],
        "package": package,
        "os": sys.platform,
        "python": platform.python_version(),
        "checks": checks,
        "started": start,
        "verified": received,
        "finished": now(),
        "cleaned": True,
    }
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Passed", ", ".join(checks))


if __name__ == "__main__":
    main()
