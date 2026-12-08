from __future__ import annotations

import dataclasses
import hashlib
import json
import zipfile
from pathlib import Path

import pytest

from omop_cohort import ingest
from omop_cohort.source import GIBLEED


def make_zip(fixture_dir: Path, path: Path) -> tuple[Path, str]:
    """A zip laid out like GiBleed's: a folder of upper-case CSVs, plus macOS clutter."""
    with zipfile.ZipFile(path, "w") as zf:
        for csv in sorted(fixture_dir.glob("*.csv")):
            zf.write(csv, f"GiBleed_5.5/{csv.stem.upper()}.csv")
            zf.writestr(f"__MACOSX/GiBleed_5.5/._{csv.stem.upper()}.csv", b"junk")
        zf.writestr("GiBleed_5.5/README.txt", "not a csv")
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_ingest_unpacks_verifies_and_is_idempotent(fixture_dir, tmp_path, capsys):
    archive, sha = make_zip(fixture_dir, tmp_path / "d.zip")
    dataset = dataclasses.replace(GIBLEED, sha256=sha)

    out = ingest.ingest(tmp_path / "raw", dataset, archive=archive)

    assert out == tmp_path / "raw" / "GiBleed_5.5" / sha[:12]
    names = sorted(p.name for p in out.iterdir())
    assert "person.csv" in names and "concept_ancestor.csv" in names
    assert not any(n.startswith("._") or n.endswith(".txt") for n in names)
    manifest = json.loads((out / "_manifest.json").read_text())
    assert manifest["sha256"] == sha and len(manifest["files"]) == 13

    # Second run: nothing to do, even without an archive to read.
    capsys.readouterr()
    ingest.ingest(tmp_path / "raw", dataset, archive=tmp_path / "missing.zip")
    assert "nothing to do" in capsys.readouterr().out


def test_ingest_rejects_a_wrong_checksum(fixture_dir, tmp_path):
    archive, _ = make_zip(fixture_dir, tmp_path / "d.zip")
    dataset = dataclasses.replace(GIBLEED, sha256="0" * 64)
    with pytest.raises(ingest.ChecksumError):
        ingest.ingest(tmp_path / "raw", dataset, archive=archive)
    assert not (tmp_path / "raw" / "GiBleed_5.5" / ("0" * 12) / "_manifest.json").exists()


def test_incomplete_directory_is_redone(fixture_dir, tmp_path):
    archive, sha = make_zip(fixture_dir, tmp_path / "d.zip")
    dataset = dataclasses.replace(GIBLEED, sha256=sha)
    out = ingest.ingest(tmp_path / "raw", dataset, archive=archive)
    (out / "person.csv").unlink()
    assert not ingest.is_complete(out, dataset)
    ingest.ingest(tmp_path / "raw", dataset, archive=archive)
    assert (out / "person.csv").exists()


def test_volume_path_is_checked():
    with pytest.raises(ValueError):
        ingest.ensure_volume("/tmp/not/a/volume")
