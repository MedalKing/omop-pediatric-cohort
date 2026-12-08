"""The dbt project on deliberately broken data: the problems real extracts have.

The fixture again, with: an overlapping second observation period, a person whose
gender is concept 0 (with a concept-0 row in the vocabulary, as OHDSI ships it), an
index concept missing from the concept table, a required field left empty, and a
site with no persons at all. The cohort must not change, and nothing may crash.
"""

from __future__ import annotations

import duckdb
import fixture_cdm
import pytest
from dbt.cli.main import dbtRunner
from test_dbt_fixture import DBT_DIR, dbt, rows

from omop_cohort import local_duckdb, report

CDM_TABLES = list(fixture_cdm.cdm.CDM_TABLES)


def broken_tables() -> dict[str, list[dict]]:
    t = fixture_cdm.tables()
    # Person 1: a second period overlapping the first, around the index date.
    t["observation_period"].append(
        {
            "observation_period_id": 101,
            "person_id": 1,
            "observation_period_start_date": "2004-01-01",
            "observation_period_end_date": "2010-12-31",
            "period_type_concept_id": 44814724,
        }
    )
    # Person 9 (in the cohort): gender not recorded.
    next(p for p in t["person"] if p["person_id"] == 9)["gender_concept_id"] = 0
    # The vocabulary's "No matching concept" row, and no row for Childhood asthma.
    t["concept"] = [c for c in t["concept"] if c["concept_id"] != fixture_cdm.CHILDHOOD_ASTHMA]
    t["concept"].append(
        {
            "concept_id": 0,
            "concept_name": "No matching concept",
            "domain_id": "Metadata",
            "vocabulary_id": "None",
            "concept_class_id": "Undefined",
            "standard_concept": None,
            "concept_code": "No matching concept",
            "valid_start_date": "1970-01-01",
            "valid_end_date": "2099-12-31",
        }
    )
    # Person 8 (not in the cohort): a condition with no start date, a required field.
    t["condition_occurrence"].append(
        {
            "condition_occurrence_id": 99,
            "person_id": 8,
            "condition_concept_id": 372328,
            "condition_start_date": None,
            "condition_type_concept_id": 32020,
        }
    )
    return t


@pytest.fixture(scope="module")
def broken(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("broken")
    raw = fixture_cdm.write(tmp / "cdm", broken_tables())
    db = tmp / "omop.duckdb"
    local_duckdb.build(raw, db, "omop_cdm")
    local_duckdb.split_sites(db, "omop_cdm", ["omop_site_a", "omop_site_b"])
    con = duckdb.connect(str(db))
    con.execute("create schema omop_site_empty")
    for table in [*CDM_TABLES, "etl_load_log"]:
        con.execute(
            f"create table omop_site_empty.{table} as select * from omop_cdm.{table} "
            + ("where false" if table in fixture_cdm.cdm.CLINICAL_TABLES else "")
        )
    con.close()

    mp = pytest.MonkeyPatch()
    mp.setenv("DBT_DUCKDB_PATH", str(db))
    # `run`, not `build`: the error-level data quality test is meant to fail here.
    dbt(tmp, "seed")
    dbt(tmp, "run", "--exclude", "tag:federated")
    for site in ("a", "b", "empty"):
        dbt(
            tmp,
            "build",
            "--select",
            "tag:cohort",
            "--indirect-selection",
            "cautious",
            "--vars",
            f"{{cdm_schema: omop_site_{site}, results_schema: omop_site_{site}_results, "
            f"site_id: site_{site}}}",
        )
    gate = dbtRunner().invoke(
        [
            "test",
            "--select",
            "assert_no_error_level_dq_failures",
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
            "--target",
            "duckdb",
            "--target-path",
            str(tmp / "target"),
            "--log-path",
            str(tmp / "logs"),
        ]
    )
    con = duckdb.connect(str(db))
    yield con, db, gate
    con.close()
    mp.undo()


def test_cohort_unchanged(broken):
    con, _, _ = broken
    got = [
        r["persons"] for r in rows(con, "select * from omop_results.cohort_attrition order by step")
    ]
    assert got == fixture_cdm.EXPECTED_ATTRITION
    entry = rows(con, "select * from omop_results.cohort_entry_events where person_id = 1")
    assert len(entry) == 1
    assert str(entry[0]["observation_period_start_date"]) == "2000-01-01"


def test_unknown_sex_and_missing_concept_name(broken):
    con, _, _ = broken
    v = {r["person_id"]: r for r in rows(con, "select * from omop_results.cohort_variables")}
    assert v[9]["sex"] == "Unknown"
    assert v[6]["index_concept_name"] == f"concept {fixture_cdm.CHILDHOOD_ASTHMA}"


def test_data_quality_catches_the_breakage(broken):
    con, _, gate = broken
    dq = {
        (r["check_id"], r["cdm_table"]): r
        for r in rows(con, "select * from omop_results.dq_results")
    }
    required = dq[("required_fields_not_null", "condition_occurrence")]
    assert required["status"] == "fail" and required["num_violated_rows"] == 1
    assert not gate.success, "the error-level gate should stop the pipeline"
    # Concept 0 is in the vocabulary but not standard; its row is counted by concept_mapped,
    # not again here. Rows whose concept is missing from the vocabulary (the two Childhood
    # asthma rows) cannot be judged and are left out: 17 rows - 1 - 2.
    std = dq[("standard_concept_in_domain", "condition_occurrence")]
    assert std["num_violated_rows"] == 0 and std["num_denominator_rows"] == 14
    assert dq[("concept_mapped", "condition_occurrence")]["num_violated_rows"] == 1
    assert dq[("gender_recorded", "person")]["num_violated_rows"] == 1


def test_empty_site(broken):
    con, _, _ = broken
    attrition = rows(con, "select * from omop_site_empty_results.cohort_attrition")
    assert attrition and all(r["persons"] == 0 for r in attrition)
    export = rows(con, "select * from omop_site_empty_results.site_export")
    assert export and all(r["n"] == 0 and not r["suppressed"] for r in export)


def test_report_renders(broken, tmp_path):
    _, db, _ = broken
    out = tmp_path / "report.md"
    report.main(["--duckdb", str(db), "--out", str(out)])
    assert "concept 4051466" in out.read_text()
