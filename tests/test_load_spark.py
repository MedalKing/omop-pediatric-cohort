"""The Spark loader on the fixture: types, dropped fields, cast failures, sites."""

from __future__ import annotations

import json

import fixture_cdm
import pytest

from omop_cohort import cdm, local_duckdb
from omop_cohort.load import MissingRequiredField, conform, load, read_csv, write_sites


def test_load_casts_to_cdm_types_and_logs(spark, tmp_path):
    rows = fixture_cdm.tables()
    rows["measurement"][0]["value_as_number"] = "not a number"
    rows["condition_occurrence"][0]["condition_start_date"] = None
    raw = fixture_cdm.write(tmp_path / "cdm", rows)

    log = {r["table_name"]: r for r in load(spark, raw, "spark_catalog", "t_cdm")}

    person = spark.table("spark_catalog.t_cdm.person")
    assert person.count() == 10
    types = dict(person.dtypes)
    assert types["person_id"] == "bigint" and types["birth_datetime"] == "timestamp"
    assert person.columns == [f.name for f in cdm.table_fields("person")]
    # Blank values are null, not empty strings.
    assert person.where("ethnicity_source_value is null").count() == 10

    assert log["measurement"]["dropped_source_fields"] == ["value_as_source_concept_id"]
    assert json.loads(log["measurement"]["cast_failures"]) == {"value_as_number": 1}
    assert log["measurement"]["cast_failure_count"] == 1
    assert log["person"]["cast_failure_count"] == 0
    # The data quality checks divide by these, so they count values, not rows.
    assert log["condition_occurrence"]["required_null_count"] == 1
    n_conditions = len(fixture_cdm.CONDITIONS)
    n_required = sum(f.required for f in cdm.table_fields("condition_occurrence"))
    assert log["condition_occurrence"]["required_value_count"] == n_conditions * n_required
    assert log["measurement"]["checked_value_count"] > 0

    # The DuckDB loader used for local runs and tests logs the same counts.
    counts = (
        "rows_loaded",
        "cast_failure_count",
        "checked_value_count",
        "required_null_count",
        "required_value_count",
    )
    duck = {
        r["table_name"]: r for r in local_duckdb.build(raw, tmp_path / "omop.duckdb", "omop_cdm")
    }
    for table in cdm.CDM_TABLES:
        assert {k: duck[table][k] for k in counts} == {k: log[table][k] for k in counts}, table
    assert spark.table("spark_catalog.t_cdm.etl_load_log").count() == len(cdm.CDM_TABLES)

    # Re-running overwrites rather than appends.
    load(spark, raw, "spark_catalog", "t_cdm", tables=("person",))
    assert spark.table("spark_catalog.t_cdm.person").count() == 10

    write_sites(spark, "spark_catalog", "t_cdm", ["t_site_a", "t_site_b"])
    a = {r.person_id for r in spark.table("spark_catalog.t_site_a.person").collect()}
    b = {r.person_id for r in spark.table("spark_catalog.t_site_b.person").collect()}
    assert a | b == set(range(1, 11)) and not a & b
    assert spark.table("spark_catalog.t_site_a.concept").count() == len(fixture_cdm.CONCEPTS)
    conditions_a = spark.table("spark_catalog.t_site_a.condition_occurrence")
    assert {r.person_id for r in conditions_a.collect()} <= a


def test_missing_required_field_fails(spark, fixture_dir):
    df = read_csv(spark, fixture_dir / "person.csv").drop("YEAR_OF_BIRTH")
    with pytest.raises(MissingRequiredField):
        conform(df, "person")
