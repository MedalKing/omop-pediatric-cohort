"""OMOP layer: the raw CSV files -> one Delta table per CDM v5.4 table.

Every file is read as text, blank strings become null, and each column is cast to the
type the CDM v5.4 specification gives it (``cdm.py``). A column that the specification
has but the file lacks is added as null (and fails the load if the field is required);
a column the file has but CDM v5.4 doesn't (GiBleed is a v5.5 export, which adds a few
fields to ``measurement``, ``observation`` and ``cdm_source``) is dropped. Values that
don't cast are kept as null and counted. All of this goes into ``etl_load_log``, which
the data quality checks read.

Each table is overwritten, so the task can be re-run.

``--sites`` also writes the simulated "sites" of the federated demo: the persons are
split in two by ``person_id`` parity, each site gets its own schema with its persons'
clinical rows and a full copy of the vocabulary. See docs/federated.md.

    omop-load --raw-root /Volumes/workspace/omop_raw/files \
        --catalog workspace --schema omop_cdm --sites omop_site_a,omop_site_b
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import (
    ArrayType,
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

from omop_cohort import cdm
from omop_cohort.ingest import read_manifest, target_dir
from omop_cohort.source import GIBLEED

SPARK_TYPES = {
    "integer": "bigint",
    "float": "double",
    "date": "date",
    "datetime": "timestamp",
    "string": "string",
}

LOAD_LOG_SCHEMA = StructType(
    [
        StructField("table_name", StringType(), False),
        StructField("source_file", StringType(), False),
        StructField("source_sha256", StringType(), True),
        StructField("rows_loaded", LongType(), False),
        StructField("cdm_fields", LongType(), False),
        StructField("missing_fields", ArrayType(StringType()), False),
        StructField("dropped_source_fields", ArrayType(StringType()), False),
        StructField("missing_field_count", LongType(), False),
        StructField("cast_failures", StringType(), False),  # JSON {field: count}
        StructField("cast_failure_count", LongType(), False),
        # Non-blank values of the non-text fields: what the cast check was evaluated on.
        StructField("checked_value_count", LongType(), False),
        # Null values in fields the CDM marks required, and how many there could be.
        StructField("required_null_count", LongType(), False),
        StructField("required_value_count", LongType(), False),
        StructField("loaded_at", TimestampType(), False),
    ]
)


class MissingRequiredField(RuntimeError):
    pass


def _blank_to_null(col: Column) -> Column:
    return F.when(F.trim(col) == "", F.lit(None)).otherwise(col)


def conform(raw: DataFrame, table: str) -> tuple[DataFrame, dict]:
    """Cast a text DataFrame to the CDM v5.4 fields of ``table``.

    Returns the conformed DataFrame (exactly the CDM fields, in spec order) and a dict
    with the fields that were missing, the source fields that were dropped, the number
    of non-blank values per field that failed to cast (and of values checked), and the
    number of nulls in required fields after casting.
    """
    source_cols = {c.lower(): c for c in raw.columns}
    spec = cdm.table_fields(table)
    spec_names = [f.name for f in spec]

    missing = [f.name for f in spec if f.name not in source_cols]
    missing_required = [f.name for f in spec if f.required and f.name not in source_cols]
    if missing_required:
        raise MissingRequiredField(f"{table}: required CDM fields missing: {missing_required}")
    dropped = sorted(c for c in source_cols if c not in spec_names)

    text = raw.select(
        *[
            _blank_to_null(F.col(f"`{source_cols[f.name]}`")).alias(f.name)
            if f.name in source_cols
            else F.lit(None).cast("string").alias(f.name)
            for f in spec
        ]
    )
    typed_cols = [
        F.col(f.name).try_cast(SPARK_TYPES[f.kind]).alias(f.name)
        if f.kind != "string"
        else F.col(f.name)
        for f in spec
    ]

    # One pass for the counts: values that were there but did not cast, values checked,
    # and nulls in required fields (a value that failed to cast is null after casting).
    def count(cond: Column, name: str) -> Column:
        return F.sum(F.when(cond, 1).otherwise(0)).alias(name)

    checks = [
        count(F.col(f.name).isNotNull() & typed.isNull(), f"fail__{f.name}")
        for f, typed in zip(spec, typed_cols, strict=True)
        if f.kind != "string"
    ]
    checks += [
        count(F.col(f.name).isNotNull(), f"checked__{f.name}") for f in spec if f.kind != "string"
    ]
    checks += [
        count(typed.isNull(), f"reqnull__{f.name}")
        for f, typed in zip(spec, typed_cols, strict=True)
        if f.required
    ]
    checks.append(F.count(F.lit(1)).alias("rows"))
    row = {k: int(v or 0) for k, v in text.select(*checks).first().asDict().items()}
    failures = {k[6:]: v for k, v in row.items() if k.startswith("fail__") and v}
    required = [f for f in spec if f.required]
    return text.select(*typed_cols), {
        "missing_fields": missing,
        "dropped_source_fields": dropped,
        "cast_failures": failures,
        "checked_value_count": sum(v for k, v in row.items() if k.startswith("checked__")),
        "required_null_count": sum(v for k, v in row.items() if k.startswith("reqnull__")),
        "required_value_count": row["rows"] * len(required),
    }


def read_csv(spark: SparkSession, path: Path) -> DataFrame:
    return (
        spark.read.option("header", True)
        .option("inferSchema", False)
        .option("multiLine", True)
        .option("escape", '"')
        .csv(str(path))
    )


def qualified(catalog: str, schema: str, table: str) -> str:
    return f"`{catalog}`.`{schema}`.`{table}`"


def write_table(df: DataFrame, name: str) -> None:
    df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)


def load(
    spark: SparkSession,
    raw_dir: Path,
    catalog: str,
    schema: str,
    tables: tuple[str, ...] = cdm.CDM_TABLES,
) -> list[dict]:
    """Load every table in ``tables`` from ``raw_dir`` into ``catalog.schema``."""
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}`")
    manifest = read_manifest(raw_dir) or {}
    loaded_at = datetime.now(UTC).replace(tzinfo=None)
    log = []
    for table in tables:
        path = raw_dir / f"{table}.csv"
        if not path.exists():
            raise FileNotFoundError(f"{path}: no file for CDM table {table}")
        df, info = conform(read_csv(spark, path), table)
        target = qualified(catalog, schema, table)
        write_table(df, target)
        rows = spark.table(target).count()
        print(f"{target}: {rows} rows; dropped {info['dropped_source_fields']}")
        log.append(
            {
                "table_name": table,
                "source_file": path.name,
                "source_sha256": manifest.get("sha256"),
                "rows_loaded": rows,
                "cdm_fields": len(cdm.table_fields(table)),
                "missing_fields": info["missing_fields"],
                "dropped_source_fields": info["dropped_source_fields"],
                "missing_field_count": len(info["missing_fields"]),
                "cast_failures": json.dumps(info["cast_failures"], sort_keys=True),
                "cast_failure_count": sum(info["cast_failures"].values()),
                "checked_value_count": info["checked_value_count"],
                "required_null_count": info["required_null_count"],
                "required_value_count": info["required_value_count"],
                "loaded_at": loaded_at,
            }
        )
    write_table(
        spark.createDataFrame(log, LOAD_LOG_SCHEMA), qualified(catalog, schema, "etl_load_log")
    )
    return log


def write_sites(spark: SparkSession, catalog: str, source_schema: str, sites: list[str]) -> None:
    """Split the persons of ``source_schema`` into ``len(sites)`` site schemas.

    Person ``p`` goes to ``sites[p mod n]``. Clinical tables are filtered to the site's
    persons; the vocabulary and cdm_source are copied whole, as every OMOP site keeps its
    own vocabulary.
    """
    n = len(sites)
    for i, site in enumerate(sites):
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{site}`")
        for table in cdm.CDM_TABLES:
            df = spark.table(qualified(catalog, source_schema, table))
            if table in cdm.CLINICAL_TABLES:
                df = df.where(F.pmod(F.col("person_id"), F.lit(n)) == i)
            elif table == "cdm_source":
                df = df.withColumn(
                    "cdm_source_name",
                    F.concat(F.col("cdm_source_name"), F.lit(f" (simulated {site})")),
                )
            write_table(df, qualified(catalog, site, table))
        persons = spark.table(qualified(catalog, site, "person")).count()
        print(f"{catalog}.{site}: {persons} persons")


def main(argv: list[str] | None = None) -> None:
    from omop_cohort.spark import get_spark

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-root", required=True, type=Path, help="as for omop-ingest")
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--schema", required=True)
    parser.add_argument("--sites", default="", help="comma-separated site schemas, or empty")
    args = parser.parse_args(argv)

    spark = get_spark()
    load(spark, target_dir(args.raw_root, GIBLEED), args.catalog, args.schema)
    sites = [s for s in args.sites.split(",") if s]
    if sites:
        write_sites(spark, args.catalog, args.schema, sites)


if __name__ == "__main__":
    main()
