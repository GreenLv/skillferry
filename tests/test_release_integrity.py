"""Negative controls for the two files carried from CI to publication."""

import hashlib
import io
import json
import sys
import tarfile
import zipfile

import pytest
from conftest import REPO_ROOT

sys.path.insert(0, str(REPO_ROOT / "scripts"))
import distributions  # noqa: E402

COMMIT = "a" * 40
VERSION = "1.2.3"
STEM = f"skillferry-{VERSION}"
INFO = STEM + ".dist-info/"
METADATA = b"Name: skillferry\nVersion: 1.2.3\n"
SOURCE = {
    "src/skillferry/__init__.py": f'__version__ = "{VERSION}"\n'.encode(),
    distributions.SOURCE: json.dumps({"commit": COMMIT}).encode(),
    "pyproject.toml": b"[project]\n",
    "LICENSE": b"test license",
}


def synthesize(directory, mutation):
    wheel = directory / f"{STEM}-py3-none-any.whl"
    source = directory / f"{STEM}.tar.gz"
    entries = {
        INFO + "METADATA": METADATA,
        INFO + "WHEEL": b"",
        INFO + "RECORD": b"",
        INFO + "entry_points.txt": b"",
        INFO + "licenses/LICENSE": SOURCE["LICENSE"],
        **{n[4:]: data for n, data in SOURCE.items() if n.startswith("src/")},
    }
    if mutation == "origin":
        entries["skillferry/_source.json"] = b"{}"
    if mutation == "version":
        entries[INFO + "METADATA"] = METADATA.replace(b"1.2.3", b"1.2.4")
    if mutation == "extra":
        entries["unexpected"] = b"file"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    with tarfile.open(source, "w:gz") as archive:
        for name, data in {**SOURCE, "PKG-INFO": METADATA}.items():
            member = tarfile.TarInfo(f"{STEM}/{name}")
            if mutation == "source" and name == distributions.SOURCE:
                data = b"{}"
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    if mutation == "extra-package":
        (directory / "another.whl").write_bytes(b"")
    digests = {
        k: hashlib.sha256(p.read_bytes()).hexdigest()
        for k, p in [("wheel", wheel), ("sdist", source)]
    }
    if mutation in digests:
        digests[mutation] = "0" * 64
    return digests


@pytest.mark.parametrize(
    "mutation",
    [
        "wheel",
        "sdist",
        "version",
        "origin",
        "extra",
        "extra-package",
        "source",
        None,
    ],
)
def test_distribution_identity_and_file_set(tmp_path, monkeypatch, mutation):
    monkeypatch.setattr(distributions, "snapshot", lambda commit: SOURCE)
    digests = synthesize(tmp_path, mutation)
    if mutation:
        with pytest.raises(ValueError):
            distributions.inspect_pair(tmp_path, COMMIT, digests=digests)
    else:
        result = distributions.inspect_pair(tmp_path, COMMIT, digests=digests)
        assert result["commit"] == COMMIT and result["version"] == VERSION
