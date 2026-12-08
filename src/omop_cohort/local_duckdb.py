"""Load the raw CSV files into a DuckDB file with the same CDM v5.4 tables as Databricks.

For running the dbt project without Databricks: the tests use it on a small fixture,
and ``scripts/run_local.sh`` on the real dataset. It follows the Spark loader's rules
(blank -> null, cast to the CDM type, fail on a missing required field, count values
that don't cast and nulls in required fields) and writes the same load log; the Spark
loader is the one the pipeline uses.

    python -m omop_cohort.local_duckdb --raw-dir data/raw/GiBleed_5.5/341fe73f27e8 \
        --db omop.duckdb --schema omop_cdm
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from omop_cohort import cdm

DUCKDB_TYPES = {
    "integer": "BIGINT",
    "float": "DOUBLE",
    "date": "DATE",
    "datetime": "TIMESTAMP",
    "string": "VARCHAR",
}


def _cast(field: cdm.Field, expr: str) -> str:
    if field.kind == "datetime":
        # ISO strings with a trailing Z, as in GiBleed, are UTC.
        return f"try_cast(replace({expr}, 'Z', '') as TIMESTAMP)"
    if field.kind == "integer":
        # DuckDB would round "1.5" to 2; Spark's cast does not accept it. Only whole numbers.
        whole = f"regexp_full_match({expr}, '\\s*-?[0-9]+\\s*')"
        return f"case when {whole} then try_cast({expr} as BIGINT) end"
    if field.kind == "string":
        return expr
    return f"try_cast({expr} as {DUCKDB_TYPES[field.kind]})"


LOG_COLUMNS = {
    "table_name": "varchar",
    "rows_loaded": "bigint",
    "cdm_fields": "bigint",
    "missing_fields": "varchar[]",
    "dropped_source_fields": "varchar[]",
    "missing_field_count": "bigint",
    "cast_failures": "varchar",
    "cast_failure_count": "bigint",
    "checked_value_count": "bigint",
    "required_null_count": "bigint",
    "required_value_count": "bigint",
}


def build(raw_dir: Path, db_path: Path, schema: str = "omop_cdm") -> list[dict]:
    import duckdb

    from omop_cohort.load import MissingRequiredField

    con = duckdb.connect(str(db_path))
    con.execute(f'create schema if not exists "{schema}"')
    log = []
    for table in cdm.CDM_TABLES:
        path = raw_dir / f"{table}.csv"
        quoted_path = str(path).replace("'", "''")
        con.execute(
            f"create or replace temp table src as select * from read_csv('{quoted_path}', "
            "header = true, all_varchar = true, quote = '\"', escape = '\"')"
        )
        source_cols = {
            c.lower(): c
            for (c,) in con.execute("select name from pragma_table_info('src')").fetchall()
        }
        spec = cdm.table_fields(table)
        missing = [f.name for f in spec if f.name not in source_cols]
        missing_required = [f.name for f in spec if f.required and f.name not in source_cols]
        if missing_required:
            raise MissingRequiredField(f"{table}: required CDM fields missing: {missing_required}")
        names = [f.name for f in spec]
        dropped = sorted(c for c in source_cols if c not in names)

        exprs, counts = [], []
        for f in spec:
            raw = (
                f"nullif(trim(\"{source_cols[f.name]}\"), '')"
                if f.name in source_cols
                else "cast(null as varchar)"
            )
            typed = _cast(f, raw)
            exprs.append(f'{typed} as "{f.name}"')
            if f.kind != "string":
                failed = f"{raw} is not null and {typed} is null"
                counts.append(f'count_if({failed}) as "fail__{f.name}"')
                counts.append(f'count({raw}) as "checked__{f.name}"')
            if f.required:
                counts.append(f'count_if({typed} is null) as "reqnull__{f.name}"')
        cur = con.execute(f"select count(*) as rows, {', '.join(counts)} from src")
        row = dict(zip([d[0] for d in cur.description], cur.fetchone(), strict=True))
        row = {k: int(v or 0) for k, v in row.items()}
        failures = {k[6:]: v for k, v in row.items() if k.startswith("fail__") and v}
        con.execute(
            f'create or replace table "{schema}"."{table}" as select {", ".join(exprs)} from src'
        )
        log.append(
            {
                "table_name": table,
                "rows_loaded": row["rows"],
                "cdm_fields": len(spec),
                "missing_fields": missing,
                "dropped_source_fields": dropped,
                "missing_field_count": len(missing),
                "cast_failures": json.dumps(failures, sort_keys=True),
                "cast_failure_count": sum(failures.values()),
                "checked_value_count": sum(v for k, v in row.items() if k.startswith("checked__")),
                "required_null_count": sum(v for k, v in row.items() if k.startswith("reqnull__")),
                "required_value_count": row["rows"] * sum(1 for f in spec if f.required),
            }
        )
    columns = ", ".join(f"{k} {v}" for k, v in LOG_COLUMNS.items())
    con.execute(f'create or replace table "{schema}".etl_load_log ({columns})')
    con.executemany(
        f'insert into "{schema}".etl_load_log values ({", ".join("?" * len(LOG_COLUMNS))})',
        [tuple(r[k] for k in LOG_COLUMNS) for r in log],
    )
    con.close()
    return log


def split_sites(db_path: Path, source_schema: str, sites: list[str]) -> None:
    """The federated demo's site schemas, as ``load.write_sites`` does on Spark."""
    import duckdb

    con = duckdb.connect(str(db_path))
    n = len(sites)
    for i, site in enumerate(sites):
        con.execute(f'create schema if not exists "{site}"')
        for table in cdm.CDM_TABLES + ("etl_load_log",):
            where = f"where person_id % {n} = {i}" if table in cdm.CLINICAL_TABLES else ""
            con.execute(
                f'create or replace table "{site}"."{table}" as '
                f'select * from "{source_schema}"."{table}" {where}'
            )
    con.close()


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--raw-dir", required=True, type=Path)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--schema", default="omop_cdm")
    parser.add_argument("--sites", default="", help="comma-separated site schemas, or empty")
    args = parser.parse_args(argv)
    for row in build(args.raw_dir, args.db, args.schema):
        print(row)
    sites = [s for s in args.sites.split(",") if s]
    if sites:
        split_sites(args.db, args.schema, sites)


if __name__ == "__main__":
    main()
