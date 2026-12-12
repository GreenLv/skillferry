"""Atomic application with per-target rollback and recoverable backups.

Every write goes through a temp-file + ``os.replace``, targets must be regular
files inside declared managed roots (symlinks are refused), and each changed
file is backed up first — raw for exact rollback and, for text targets, an
additional credential-redacted copy for safe human inspection. A failure rolls
back the failing target group and every previously applied target group.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import stat
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from .models import FileCopy, FileDelete, SyncPlan, TextWrite
from .paths import is_linklike
from .state import (
    STATE_SCHEMA,
    backup_root,
    bytes_hash,
    ledger_bytes,
    ledger_file,
    load_ledger,
    save_ledger,
    snapshot,
    state_root,
    tree_entries,
    workspace_id,
)


class ApplyError(RuntimeError):
    pass


_UNCHECKED = object()


def _atomic_write(path: Path, data: bytes, mode: int, *, expected=_UNCHECKED) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp_path = Path(temporary)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temp_path, mode)
        # Editors need not participate in the apply lock. Check after fsync to
        # avoid replacing content edited while preparing a large write.
        if expected is not _UNCHECKED and snapshot(path) != expected:
            raise ApplyError("destination changed before replacement")
        os.replace(temp_path, path)
    finally:
        if temp_path.exists():
            temp_path.unlink()


def _safe_target(path: Path, roots: list[Path]) -> None:
    if ".." in path.parts:
        raise ApplyError("target path contains parent traversal")
    for root in roots:
        try:
            relative = path.relative_to(root)
            break
        except ValueError:
            continue
    else:
        raise ApplyError(f"target escapes every managed root: {path}")
    if is_linklike(root):
        raise ApplyError(f"managed root is a symlink or junction: {root}")
    current = root
    for part in relative.parts[:-1]:
        current = current / part
        if is_linklike(current):
            raise ApplyError(f"target parent is a symlink or junction: {current}")
    if is_linklike(path):
        raise ApplyError(f"target is a symlink or junction: {path}")
    if path.exists() and not path.is_file():
        raise ApplyError(f"target is not a regular file: {path}")


class VerificationConflict(ApplyError):
    def __init__(self, plan):
        self.plan = plan
        super().__init__("apply verification found conflicts")


@contextmanager
def _apply_lock():
    """All workspaces sharing a state directory may write to the same resources."""
    root = state_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = root / ".apply.lock"
    if is_linklike(path):
        raise ApplyError("unsafe apply lock")
    with path.open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ApplyError("another apply is active or locking is unavailable") from exc
        yield


@dataclass
class Undo:
    target: Path
    roots: list[Path]
    backup: Path | None
    mode: int | None
    before: tuple | None
    expected: tuple | None = None

    def expect(self, data: bytes, mode: int) -> None:
        # Windows chmod only controls the read-only bit on regular files.
        if os.name == "nt":
            mode = 0o666 if mode & stat.S_IWRITE else 0o444
            if self.target.suffix.lower() in {".exe", ".com", ".bat", ".cmd"}:
                mode |= 0o111
        self.expected = (bytes_hash(data), mode)


def _backup(path: Path, roots: list[Path], directory: Path, *, redact=False) -> Undo:
    _safe_target(path, roots)
    before = snapshot(path)
    if before is None:
        return Undo(path, roots, None, None, None)
    index, root = next((i, r) for i, r in enumerate(roots) if path.is_relative_to(r))
    relative = path.relative_to(root) if root != path else Path(path.name)
    backup = directory / str(index) / relative
    data = path.read_bytes()
    if bytes_hash(data) != before[0]:
        raise ApplyError("file changed during backup; re-plan")
    _atomic_write(backup, data, 0o600)
    if redact:
        # Secrets can be nested, multiline, or named arbitrarily. A summary
        # cannot accidentally expose values from fields we don't recognize.
        summary = f"<redacted> {len(data)} bytes; restore from the private original\n"
        _atomic_write(backup.with_name(backup.name + ".redacted"), summary.encode(), 0o600)
    return Undo(path, roots, backup, before[1], before)


def _restore(undo: Undo) -> None:
    _safe_target(undo.target, undo.roots)
    current = snapshot(undo.target)
    if current == undo.before:
        return
    if current != undo.expected:
        raise ApplyError("file changed after write; preserving newer content")
    if undo.backup is None:
        undo.target.unlink(missing_ok=True)
    else:
        data = undo.backup.read_bytes()
        if bytes_hash(data) != undo.before[0]:
            raise ApplyError("backup content changed")
        _atomic_write(undo.target, data, undo.mode, expected=undo.expected)
    if snapshot(undo.target) != undo.before:
        raise ApplyError("restore did not match original")


def _mutate(operation, item: Undo, plan: SyncPlan, attempted: list[Undo]) -> None:
    _safe_target(item.target, item.roots)
    if snapshot(item.target) != item.before:
        raise ApplyError("target changed since backup; re-plan")
    if isinstance(operation, FileCopy):
        data = operation.source.read_bytes()
        mode = operation.mode
        if mode is None:
            mode = stat.S_IMODE(operation.source.stat().st_mode) & 0o777
        expected = plan.observations.get(operation.source)
        if expected is not None and (
            bytes_hash(data) != expected[0] or snapshot(operation.source) != expected
        ):
            raise ApplyError("source changed during apply; re-plan")
    elif isinstance(operation, TextWrite):
        data, mode = operation.text.encode("utf-8"), operation.mode
    elif isinstance(operation, FileDelete):
        attempted.append(item)
        item.target.unlink()
        return
    else:
        raise ApplyError("unsupported operation")
    item.expect(data, mode)
    attempted.append(item)
    _atomic_write(item.target, data, mode, expected=item.before)


def _verify_inputs(plan: SyncPlan) -> None:
    for directory, entries in plan.trees.items():
        if tree_entries(directory) != entries:
            raise ApplyError("Skill directory changed after planning, re-plan")
    for path, expected in plan.observations.items():
        if snapshot(path) != expected:
            raise ApplyError(f"input changed after planning: {path.name}; re-plan")


def apply_plan(plan: SyncPlan) -> Path:
    if plan.conflicts:
        raise VerificationConflict(plan)
    with _apply_lock():
        _verify_inputs(plan)
        if plan.refresh is not None:
            # Rebuild under the lock. This is the sole pass that reads secret values.
            verified = plan.refresh(True)
            if verified.conflicts:
                raise VerificationConflict(verified)
            if verified.observations != plan.observations or verified.trees != plan.trees:
                raise ApplyError("source, target or ledger changed after planning; re-plan")
            approved = {c.path for c in plan.changes}
            if any(c.path not in approved for c in verified.changes):
                raise ApplyError("new operations require a fresh plan")
            result = _commit(verified)
            # Return the operations actually performed, without retaining rendered secrets.
            plan.changes = verified.changes
            plan.ledger_changed = verified.ledger_changed
            plan.pending.clear()
            return result
        return _commit(plan)


def _private_backup(directory: Path) -> None:
    if os.name != "nt":
        directory.chmod(0o700)
        return
    # Restrict inheritance on the empty directory before creating any backup.
    import re
    import subprocess

    tools = Path(os.environ["SystemRoot"]) / "System32"
    identity = subprocess.run(
        [str(tools / "whoami.exe"), "/user", "/fo", "csv", "/nh"], capture_output=True
    )
    sid = re.search(rb'"(S-1-[0-9-]+)"', identity.stdout)
    if identity.returncode or sid is None:
        raise ApplyError("cannot establish the Windows account for private backups")
    _set_backup_acl(directory, sid.group(1).decode("ascii"))


def _set_backup_acl(directory: Path, sid: str) -> None:
    """Replace both inherited and explicit grants on a new, empty backup directory."""
    import ctypes as ct
    from ctypes import wintypes as wt

    # Python's Windows mkdir(0700) can add an explicit Administrators rule.
    # A protected DACL with one inheritable rule also covers all nested backups.
    advapi = ct.WinDLL("advapi32", use_last_error=True)
    convert = advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = (wt.LPCWSTR, wt.DWORD, ct.POINTER(ct.c_void_p), wt.LPDWORD)
    convert.restype = wt.BOOL
    get_acl = advapi.GetSecurityDescriptorDacl
    get_acl.argtypes = (ct.c_void_p, wt.LPBOOL, ct.POINTER(ct.c_void_p), wt.LPBOOL)
    get_acl.restype = wt.BOOL
    set_acl = advapi.SetNamedSecurityInfoW
    set_acl.argtypes = (
        wt.LPWSTR,
        ct.c_int,
        wt.DWORD,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
        ct.c_void_p,
    )
    set_acl.restype = wt.DWORD
    free = ct.WinDLL("kernel32").LocalFree
    free.argtypes = (ct.c_void_p,)
    free.restype = ct.c_void_p

    descriptor, acl = ct.c_void_p(), ct.c_void_p()
    present, defaulted = wt.BOOL(), wt.BOOL()
    if not convert(f"D:P(A;OICI;FA;;;{sid})", 1, ct.byref(descriptor), None):
        raise ApplyError("cannot create private backup permissions")
    try:
        result = get_acl(descriptor, ct.byref(present), ct.byref(acl), ct.byref(defaulted))
        if not result or not present.value or not acl.value:
            raise ApplyError("invalid Windows backup permissions")
        # SE_FILE_OBJECT, PROTECTED_DACL_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
        status = set_acl(str(directory), 1, 0x80000004, None, None, acl, None)
        if status:
            raise ApplyError(f"cannot secure the Windows backup directory (error {status})")
    finally:
        free(descriptor)


def _commit(plan: SyncPlan) -> Path:
    operations = [
        (group, op)
        for group in plan.applies.values()
        for op in [*group.copies, *group.writes, *group.deletes]
    ]
    if not operations and not plan.ledger_changed:
        return state_root()
    identifier = workspace_id(plan.workspace_root)
    ledger_path = ledger_file(identifier)
    ledger = load_ledger(plan.workspace_root)
    parent = backup_root(identifier)
    for folder in (parent.parent, parent):
        if is_linklike(folder):
            raise ApplyError("unsafe backup directory")
        folder.mkdir(mode=0o700, exist_ok=True)
    backup_dir = Path(
        tempfile.mkdtemp(prefix=dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S%fZ-"), dir=parent)
    )
    _private_backup(backup_dir)
    previous = _backup(ledger_path, [ledger_path.parent], backup_dir / "ledger")
    prepared = []
    for group, op in operations:
        item = _backup(
            op.target,
            group.roots,
            backup_dir / group.target,
            redact=isinstance(op, TextWrite) and op.redact_backup,
        )
        prepared.append((op, item))
    manifest = [
        {
            "path": str(item.target),
            "mode": item.mode,
            "backup": str(item.backup.relative_to(backup_dir)) if item.backup else None,
        }
        for item in [previous, *(u for _, u in prepared)]
    ]
    _atomic_write(backup_dir / "restore.json", json.dumps(manifest, indent=2).encode(), 0o600)
    _verify_inputs(plan)
    attempted: list[Undo] = []
    try:
        for operation, item in prepared:
            _mutate(operation, item, plan, attempted)
        ledger["schema_version"] = STATE_SCHEMA
        ledger["platform"] = plan.platform
        for target, group in plan.applies.items():
            if group.ledger:
                ledger["targets"][target] = group.ledger
        if snapshot(ledger_path) != previous.before:
            raise ApplyError("ledger changed after planning")
        for item in attempted:
            if snapshot(item.target) != item.expected:
                raise ApplyError("target changed during apply")
        previous.expect(ledger_bytes(ledger), 0o600)
        attempted.append(previous)
        save_ledger(ledger, expected=previous.before)
        if snapshot(ledger_path) != previous.expected:
            raise ApplyError("could not verify written ledger")
    except BaseException as exc:
        failed = []
        for item in reversed(attempted):
            try:
                _restore(item)
            except Exception:
                failed.append(str(item.target))
        if failed:
            raise ApplyError(
                f"rollback incomplete: {', '.join(failed)}; backups: {backup_dir}"
            ) from exc
        raise ApplyError("apply failed; rollback verified") from exc
    return backup_dir
