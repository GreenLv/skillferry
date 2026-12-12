#!/usr/bin/env python3
"""Build a repeatable pair from one commit or verify received distributions."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "src/skillferry/_source.json"


def require(condition, message: str) -> None:
    if not condition:
        raise ValueError(message)


def git(*args) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def head() -> str:
    return git("rev-parse", "HEAD").decode().strip()


def snapshot(commit: str) -> dict[str, bytes]:
    """Read Git blobs without working-tree exclusions or checkout conversions."""
    require(re.fullmatch("[0-9a-f]{40}", commit), "invalid commit")
    files = {}
    raw = git("archive", "--format=tar", commit)
    with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
        for item in archive:
            if item.isdir():
                continue
            require(item.isfile(), "unexpected non-file in source")
            files[item.name] = archive.extractfile(item).read()
    require(SOURCE not in files, "source identity must be generated from Git")
    files[SOURCE] = (json.dumps({"commit": commit}) + "\n").encode()
    return files


def version(files: dict[str, bytes]) -> str:
    data = files["src/skillferry/__init__.py"].decode()
    values = re.findall(r'^__version__ = "([0-9]+\.[0-9]+\.[0-9]+)"$', data, re.M)
    require(len(values) == 1, "expected one stable version")
    return values[0]


def inventory(path: Path) -> dict[str, bytes]:
    """Inspect raw members without extracting untrusted archive paths."""
    entries = {}
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as archive:
            for item in archive.infolist():
                require(item.filename not in entries, "duplicate wheel path")
                require((item.external_attr >> 28) != 10, "link inside wheel")
                entries[item.filename] = archive.read(item)
    else:
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:
                require(member.isfile() and member.name not in entries, "invalid sdist entry")
                entries[member.name] = archive.extractfile(member).read()
    return entries


def inspect_pair(folder: Path, commit: str, *, digests: dict | None = None) -> dict:
    files = snapshot(commit)
    release = version(files)
    stem = f"skillferry-{release}"
    names = {"wheel": f"{stem}-py3-none-any.whl", "sdist": f"{stem}.tar.gz"}
    require({p.name for p in folder.iterdir()} == set(names.values()), "unexpected package set")
    result = {"commit": commit, "version": release}
    for kind, filename in names.items():
        path = folder / filename
        require(path.is_file() and not path.is_symlink(), "expected a regular distribution")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digests is not None:
            require(digest == digests[kind], f"{kind} digest mismatch")
        data = inventory(path)
        if kind == "wheel":
            info = f"{stem}.dist-info/"
            metadata = info + "METADATA"
            expected = {
                name[4:]: value
                for name, value in files.items()
                if name.startswith("src/skillferry/")
            }
            generated = {
                info + name for name in ("WHEEL", "RECORD", "entry_points.txt", "METADATA")
            }
            expected[info + "licenses/LICENSE"] = files["LICENSE"]
        else:
            metadata = f"{stem}/PKG-INFO"
            expected = {
                f"{stem}/{name}": value
                for name, value in files.items()
                if name.startswith(
                    (
                        "src/skillferry/",
                        "examples/starter-workspace/",
                        "scripts/",
                        "tests/",
                        "skills/",
                    )
                )
                or name
                in {".gitignore", "pyproject.toml", "README.md", "README.zh-CN.md", "LICENSE"}
            }
            generated = {metadata}
        delta = set(data) ^ (set(expected) | generated)
        require(not delta, f"unexpected {kind} inventory: {sorted(delta)}")
        for name, value in expected.items():
            require(data[name] == value, f"{kind} does not match Git input: {name}")
        fields = BytesParser().parsebytes(data[metadata])
        require(
            fields["Name"] == "skillferry" and fields["Version"] == release,
            "wrong distribution metadata",
        )
        result[kind] = {
            "name": filename,
            "sha256": digest,
            "size": path.stat().st_size,
            "files": len(data),
        }
    return result


def build(folder: Path, commit: str) -> None:
    require(not git("status", "--porcelain"), "build requires a clean checkout")
    require(not folder.exists() or not any(folder.iterdir()), "use an empty output directory")
    files = snapshot(commit)
    env = dict(
        os.environ, SOURCE_DATE_EPOCH=git("show", "-s", "--format=%ct", commit).decode().strip()
    )
    with tempfile.TemporaryDirectory() as temp:
        outputs = []
        for n in range(2):
            work = Path(temp) / str(n)
            source = work / "source"
            for name, data in files.items():
                require(
                    ".." not in PurePosixPath(name).parts and not name.startswith("/"),
                    "invalid source path",
                )
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
            output = work / "packages"
            subprocess.run(
                [sys.executable, "-m", "build", "--no-isolation", "--outdir", str(output)],
                check=True,
                env=env,
                cwd=source,
            )
            outputs.append((output, inspect_pair(output, commit)))
        require(outputs[0][1] == outputs[1][1], "repeated builds differ")
        folder.mkdir(parents=True, exist_ok=True)
        for archive in outputs[0][0].iterdir():
            with (folder / archive.name).open("xb") as handle:
                handle.write(archive.read_bytes())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--tag")
    parser.add_argument("--wheel")
    parser.add_argument("--sdist")
    parser.add_argument("--outputs", type=Path)
    args = parser.parse_args()
    require(args.commit == head(), "checkout and expected commit differ")
    if args.action == "build":
        build(args.directory.resolve(), args.commit)
        digests = None
    else:
        digests = {"wheel": args.wheel, "sdist": args.sdist}
    result = inspect_pair(args.directory, args.commit, digests=digests)
    if args.tag:
        require("v" + result["version"] == args.tag, "wrong version for release tag")
    print(json.dumps(result, sort_keys=True))
    if args.outputs:
        with args.outputs.open("a", encoding="utf-8") as handle:
            for kind in ("wheel", "sdist"):
                print(kind + "=" + result[kind]["sha256"], file=handle)
                print(kind + "_size=" + str(result[kind]["size"]), file=handle)


if __name__ == "__main__":
    main()
