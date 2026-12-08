from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

import fixture_cdm  # noqa: E402


@pytest.fixture
def fixture_dir(tmp_path: Path) -> Path:
    return fixture_cdm.write(tmp_path / "cdm")


@pytest.fixture(scope="session")
def spark(tmp_path_factory):
    if shutil.which("java") is None and not _java_home():
        pytest.skip("no Java for local Spark")
    from omop_cohort.spark import get_spark

    warehouse = tmp_path_factory.mktemp("warehouse")
    import os

    os.chdir(warehouse)  # spark-warehouse/ and metastore_db/ go here
    session = get_spark()
    yield session
    session.stop()


def _java_home() -> bool:
    import os

    return bool(os.environ.get("JAVA_HOME"))
