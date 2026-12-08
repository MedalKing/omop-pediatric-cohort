"""The OMOP CDM v5.4 field specification for the tables this project loads.

``cdm_v54_fields.csv`` is a subset of ``inst/csv/OMOP_CDMv5.4_Field_Level.csv`` from
https://github.com/OHDSI/CommonDataModel (tag v5.5.0, Apache License 2.0): the columns
name, required flag, data type, primary and foreign keys, for the tables in
``CDM_TABLES``. The loader casts every source file to these fields, and the
conformance checks compare the loaded tables with them.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import cache
from importlib import resources

# The clinical tables first (each has a person_id), then the vocabulary and metadata.
CLINICAL_TABLES = (
    "person",
    "observation_period",
    "visit_occurrence",
    "condition_occurrence",
    "drug_exposure",
    "procedure_occurrence",
    "measurement",
    "observation",
    "death",
)
VOCABULARY_TABLES = ("concept", "concept_ancestor", "vocabulary")
METADATA_TABLES = ("cdm_source",)
CDM_TABLES = CLINICAL_TABLES + VOCABULARY_TABLES + METADATA_TABLES


@dataclass(frozen=True)
class Field:
    table: str
    name: str
    required: bool
    datatype: str  # as in the spec: integer, bigint, float, date, datetime, varchar(n)
    primary_key: bool
    fk_table: str | None

    @property
    def kind(self) -> str:
        """integer, float, date, datetime or string."""
        t = self.datatype.lower()
        if t in ("integer", "bigint"):
            return "integer"
        if t == "float":
            return "float"
        if t in ("date", "datetime"):
            return t
        if t.startswith("varchar"):
            return "string"
        raise ValueError(f"{self.table}.{self.name}: unknown CDM datatype {self.datatype}")


def _flag(value: str) -> bool:
    return value.strip().upper() == "TRUE"


@cache
def fields() -> dict[str, tuple[Field, ...]]:
    """Fields per table, in the order of the specification."""
    text = resources.files("omop_cohort").joinpath("cdm_v54_fields.csv").read_text("utf-8")
    out: dict[str, list[Field]] = {}
    for row in csv.DictReader(text.splitlines()):
        fk = row["fkTableName"].strip().lower()
        out.setdefault(row["cdmTableName"], []).append(
            Field(
                table=row["cdmTableName"],
                name=row["cdmFieldName"],
                required=_flag(row["isRequired"]),
                datatype=row["cdmDatatype"],
                primary_key=_flag(row["isPrimaryKey"]),
                fk_table=None if fk in ("", "na") else fk,
            )
        )
    return {table: tuple(f) for table, f in out.items()}


def table_fields(table: str) -> tuple[Field, ...]:
    try:
        return fields()[table]
    except KeyError:
        raise KeyError(f"{table} is not one of the CDM tables this project loads") from None
