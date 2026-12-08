"""The dbt project on DuckDB against the hand-made fixture, whose answers are known.

Runs the same commands as the Databricks job's dbt task: the pooled build, the cohort
models on each simulated site, and the coordinator.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import fixture_cdm
import pytest
from dbt.cli.main import dbtRunner

from omop_cohort import local_duckdb, report

DBT_DIR = Path(__file__).parents[1] / "dbt"


def dbt(tmp_path: Path, *args: str) -> None:
    result = dbtRunner().invoke(
        [
            *args,
            "--project-dir",
            str(DBT_DIR),
            "--profiles-dir",
            str(DBT_DIR),
            "--target",
            "duckdb",
            "--target-path",
            str(tmp_path / "target"),
            "--log-path",
            str(tmp_path / "logs"),
        ]
    )
    assert result.success, f"dbt {' '.join(args)} failed: {result.exception}"


@pytest.fixture(scope="module")
def built(tmp_path_factory, monkeypatch_module):
    tmp = tmp_path_factory.mktemp("dbt")
    raw = fixture_cdm.write(tmp / "cdm")
    db = tmp / "omop.duckdb"
    local_duckdb.build(raw, db, "omop_cdm")
    local_duckdb.split_sites(db, "omop_cdm", ["omop_site_a", "omop_site_b"])
    monkeypatch_module.setenv("DBT_DUCKDB_PATH", str(db))

    dbt(tmp, "build", "--exclude", "tag:federated")
    for site in ("a", "b"):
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
    dbt(tmp, "build", "--select", "tag:federated")
    # dbt ran in this process and may still hold the file open with default settings.
    con = duckdb.connect(str(db))
    yield con, db
    con.close()


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def rows(con, sql):
    cur = con.execute(sql)
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r, strict=True)) for r in cur.fetchall()]


def test_attrition(built):
    con, _ = built
    got = [
        r["persons"] for r in rows(con, "select * from omop_results.cohort_attrition order by step")
    ]
    assert got == fixture_cdm.EXPECTED_ATTRITION


def test_cohort_members_and_dates(built):
    con, _ = built
    cohort = rows(con, "select * from omop_results.asthma_cohort order by subject_id")
    assert {r["subject_id"] for r in cohort} == fixture_cdm.EXPECTED_COHORT
    six = next(r for r in cohort if r["subject_id"] == 6)
    # Index = the first record in the concept set, a descendant of Asthma.
    assert str(six["cohort_start_date"]) == "2008-02-01"
    assert str(six["cohort_end_date"]) == "2009-01-31"


def test_variables(built):
    con, _ = built
    v = {r["person_id"]: r for r in rows(con, "select * from omop_results.cohort_variables")}
    assert v[1]["age_at_index"] == 5 and v[9]["age_at_index"] == 17
    assert v[6]["index_concept_name"] == "Childhood asthma"
    assert v[1]["atopic_dermatitis"] == 1 and v[6]["allergic_rhinitis"] == 1
    assert v[1]["ics_followup"] == 1 and v[1]["saba_followup"] == 1
    assert v[9]["ics_followup"] == 0  # the exposure is after follow-up ends
    assert v[6]["ocs_followup"] == 1
    assert v[1]["inpatient_visits_followup"] == 1 and v[6]["emergency_visits_followup"] == 1
    assert {v[p]["sex"] for p in v} == {"FEMALE", "MALE"}


def test_data_quality_flags_known_problems(built):
    con, _ = built
    dq = {
        (r["check_id"], r["cdm_table"]): r
        for r in rows(con, "select * from omop_results.dq_results")
    }
    unmapped = dq[("concept_mapped", "condition_occurrence")]
    assert unmapped["num_violated_rows"] == 1 and not unmapped["passed"]
    assert dq[("primary_key_unique", "person")]["passed"]
    assert not [r for r in dq.values() if r["severity"] == "error" and r["status"] == "fail"]
    # The fixture has no death records, so the checks against them say nothing.
    death = dq[("required_fields_not_null", "death")]
    assert death["status"] == "not evaluable" and death["passed"] is None


def test_federated_sites_add_up(built):
    con, _ = built
    fed = rows(
        con,
        "select * from omop_results.federated_summary where kind = 'attrition' order by sort_order",
    )
    # Steps with 1-4 persons at a site are hidden; the others are rounded to the nearest
    # 5 at each site, so the totals are within 2 + 2 of the pooled count.
    for r, expected in zip(fed, fixture_cdm.EXPECTED_ATTRITION, strict=True):
        if r["total_n"] is not None:
            assert abs(r["total_n"] - expected) <= 4
        else:
            assert r["site_a_suppressed"] or r["site_b_suppressed"]
    for site in ("a", "b"):
        exports = rows(con, f"select * from omop_site_{site}_results.site_export")
        assert exports
        assert all(r["n"] is None or r["n"] % 5 == 0 for r in exports)
        assert all((r["n"] is None) == r["suppressed"] for r in exports)


def test_report_renders(built, tmp_path):
    _, db = built
    out = tmp_path / "report.md"
    report.main(["--duckdb", str(db), "--out", str(out)])
    text = out.read_text()
    assert "| 6 | Exclude: cystic fibrosis on or before index | 3 | 1 |" in text
    assert "## Federated-style demo (simulation)" in text
