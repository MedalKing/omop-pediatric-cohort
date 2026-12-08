"""The one input dataset, pinned to a commit and a checksum.

OHDSI's Eunomia "GiBleed" dataset: 2,694 synthetic patients generated with Synthea and
converted to the OMOP CDM with ETL-Synthea, with the vocabulary subset its records use.
It is hosted in https://github.com/OHDSI/EunomiaDatasets (Apache License 2.0). The data
is not committed here: the pipeline downloads it and checks the SHA-256 below, so a run
always starts from the same bytes.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Dataset:
    name: str
    url: str
    sha256: str
    licence: str
    homepage: str

    @property
    def short_sha(self) -> str:
        return self.sha256[:12]


EUNOMIA_COMMIT = "3d349dcdd79cc346b8e36eb837e49feffe7f7497"

GIBLEED = Dataset(
    name="GiBleed_5.5",
    url=(
        "https://raw.githubusercontent.com/OHDSI/EunomiaDatasets/"
        f"{EUNOMIA_COMMIT}/datasets/GiBleed/GiBleed_5.5.zip"
    ),
    sha256="341fe73f27e8f3fb789034e2434b955060591a06fe42fc67c9da3e7cc90acd10",
    licence="Apache-2.0",
    homepage="https://github.com/OHDSI/EunomiaDatasets",
)
