"""Raw layer: download the pinned dataset, verify it, and unpack its CSV files.

The files land in ``<raw_root>/<dataset name>/<sha256[:12]>/``, with a ``_manifest.json``
listing the source URL, the checksum and every file. A run whose manifest is already
there and matches does nothing, so the task is safe to re-run. The same code writes to a
Unity Catalog volume (``/Volumes/<catalog>/<schema>/<volume>``) on Databricks or to a
local folder.

    omop-ingest --raw-root /Volumes/workspace/omop_raw/files
    omop-ingest --raw-root data/raw
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import urllib.request
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from omop_cohort.source import GIBLEED, Dataset

MANIFEST = "_manifest.json"


class ChecksumError(RuntimeError):
    pass


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def target_dir(raw_root: Path, dataset: Dataset) -> Path:
    return raw_root / dataset.name / dataset.short_sha


def read_manifest(directory: Path) -> dict | None:
    path = directory / MANIFEST
    if not path.exists():
        return None
    return json.loads(path.read_text())


def is_complete(directory: Path, dataset: Dataset) -> bool:
    """The manifest is there, names this checksum, and every file it lists exists."""
    manifest = read_manifest(directory)
    if manifest is None or manifest.get("sha256") != dataset.sha256:
        return False
    return all(
        (directory / f["name"]).exists() and (directory / f["name"]).stat().st_size == f["bytes"]
        for f in manifest["files"]
    )


def download(url: str, dest: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "omop-pediatric-cohort"})
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("wb") as out:
        shutil.copyfileobj(response, out)


def extract_csvs(archive: Path, directory: Path) -> list[dict]:
    """Unpack the CSV files flat into ``directory``, named in lower case (PERSON.csv ->
    person.csv). Only the base name of each entry is used, so an entry cannot write
    outside the directory; macOS metadata entries are skipped."""
    files = []
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            path = PurePosixPath(info.filename)
            if info.is_dir() or path.suffix.lower() != ".csv" or "__MACOSX" in path.parts:
                continue
            name = path.name.lower()
            with zf.open(info) as src, (directory / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)
            files.append({"name": name, "bytes": info.file_size})
    if not files:
        raise RuntimeError(f"no CSV files in {archive}")
    return sorted(files, key=lambda f: f["name"])


def ingest(raw_root: Path, dataset: Dataset = GIBLEED, archive: Path | None = None) -> Path:
    """Make sure the dataset's CSV files are in ``raw_root``; return their directory.

    ``archive`` uses a local copy of the zip instead of downloading it (tests). The
    checksum is verified either way.
    """
    directory = target_dir(raw_root, dataset)
    if is_complete(directory, dataset):
        print(f"{directory}: already complete, nothing to do")
        return directory

    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "dataset.zip"
        if archive is None:
            print(f"downloading {dataset.url}")
            download(dataset.url, local)
        else:
            shutil.copyfile(archive, local)
        actual = sha256_of(local)
        if actual != dataset.sha256:
            raise ChecksumError(f"{dataset.name}: expected sha256 {dataset.sha256}, got {actual}")

        directory.mkdir(parents=True, exist_ok=True)
        files = extract_csvs(local, directory)

    manifest = {
        "dataset": dataset.name,
        "url": dataset.url,
        "sha256": dataset.sha256,
        "licence": dataset.licence,
        "homepage": dataset.homepage,
        "ingested_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "files": files,
    }
    # The manifest is written last: a run that fails half-way leaves no manifest, and the
    # next run starts over.
    (directory / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"{directory}: {len(files)} files")
    return directory


def ensure_volume(volume_path: str) -> None:
    """Create the schema and volume behind ``/Volumes/<catalog>/<schema>/<volume>``."""
    parts = PurePosixPath(volume_path).parts
    if len(parts) < 5 or parts[1] != "Volumes":
        raise ValueError(f"not a volume path: {volume_path}")
    catalog, schema, volume = parts[2], parts[3], parts[4]
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}`")
    spark.sql(f"CREATE VOLUME IF NOT EXISTS `{catalog}`.`{schema}`.`{volume}`")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-root", required=True, help="volume path or local folder")
    args = parser.parse_args(argv)
    if args.raw_root.startswith("/Volumes/"):
        ensure_volume(args.raw_root)
    ingest(Path(args.raw_root))


if __name__ == "__main__":
    main()
