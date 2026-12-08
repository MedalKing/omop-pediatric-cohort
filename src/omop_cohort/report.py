"""The cohort report: attrition, Table 1, data quality and coverage, as Markdown.

Reads the tables that dbt builds (and the load log) and renders one Markdown file. On
Databricks the job's last task writes it to the volume; ``scripts/fetch_report.sh``
copies it into ``reports/``. Locally it reads a DuckDB file instead.

    omop-report --catalog workspace --results-schema omop_results --cdm-schema omop_cdm \
        --out /Volumes/workspace/omop_raw/files/reports/cohort_report.md
    python -m omop_cohort.report --duckdb omop.duckdb --out reports/local.md
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from omop_cohort.source import GIBLEED

Rows = list[dict]

# table name -> (schema role, ORDER BY)
TABLES = {
    "cohort_attrition": ("results", "step"),
    "cohort_table1": ("results", "section_order, sort_order, characteristic"),
    "dq_results": ("results", "check_number"),
    "coverage_summary": ("results", "sort_order"),
    "concept_sets": ("results", "concept_set, concept_id"),
    "concept_set_items": ("results", "concept_set, concept_id"),
    "federated_summary": ("results", "kind, sort_order, label"),
    "etl_load_log": ("cdm", "table_name"),
    "cdm_source": ("cdm", "cdm_source_name"),
}
OPTIONAL = {"federated_summary"}


def read_tables(query: Callable[[str], Rows], schemas: dict[str, str]) -> dict[str, Rows]:
    """Run ``select *`` on each report table through ``query``; optional tables that
    don't exist come back empty."""
    out = {}
    for table, (role, order) in TABLES.items():
        sql = f"select * from {schemas[role]}.{table} order by {order}"
        try:
            out[table] = query(sql)
        except Exception:
            if table not in OPTIONAL:
                raise
            out[table] = []
    return out


def _n(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value:,}" if isinstance(value, int) else str(value)


def _num(value, digits: int = 1, sep: str = ",") -> str:
    if value is None:
        return ""
    value = float(value)
    out = f"{value:,.0f}" if value.is_integer() else f"{value:,.{digits}f}"
    return out if sep == "," else out.replace(",", sep)


def _table(headers: list[str], rows: list[list], align: str | None = None) -> str:
    align = align or "l" * len(headers)
    sep = ["---:" if a == "r" else "---" for a in align]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def _is_calendar_year(label: str) -> bool:
    """A calendar year (printed without a thousands separator), not an age in years."""
    label = label.lower()
    return "year" in label and "years" not in label and "person-years" not in label


def table1_rows(rows: Rows) -> list[list]:
    out, section = [], None
    for r in rows:
        continuous = r.get("row_type", "count" if r["median"] is None else "continuous") == (
            "continuous"
        )
        if r["section"] != section:
            section = r["section"]
            if not continuous and r["section"] != "Cohort":
                out.append([f"**{section}**", ""])
        if continuous:
            if not r["n"]:
                out.append([f"**{section}**, median [IQR]", "n/a (no persons)"])
                continue
            sep = "" if _is_calendar_year(section) else ","
            q = [_num(r.get(k), sep=sep) for k in ("median", "q1", "q3", "min_value", "max_value")]
            text = f"{q[0]} [{q[1]}, {q[2]}]"
            if r.get("min_value") is not None:
                text += f"; range {q[3]}–{q[4]}"
            out.append([f"**{section}**, median [IQR]; range", text])
        elif r["section"] == "Cohort":
            out.append([f"**{r['characteristic']}**", _n(r["n"])])
        else:
            pct = "" if r["pct"] is None else f" ({_num(r['pct'])}%)"
            out.append([f"&nbsp;&nbsp;{r['characteristic']}", f"{_n(r['n'])}{pct}"])
    return out


DQ_COLUMNS = ("checks", "passed", "error", "warn", "not evaluable")


def _dq_status(r: dict) -> str:
    if "status" in r:
        return r["status"]
    return "pass" if r["passed"] else "fail"


def dq_summary(rows: Rows) -> list[list]:
    cats: dict[str, dict[str, int]] = {}
    for r in rows:
        c = cats.setdefault(r["category"], dict.fromkeys(DQ_COLUMNS, 0))
        c["checks"] += 1
        status = _dq_status(r)
        if status == "pass":
            c["passed"] += 1
        elif status == "fail":
            c[r["severity"]] += 1
        else:
            c["not evaluable"] += 1
    total = {k: sum(c[k] for c in cats.values()) for k in DQ_COLUMNS}
    out = [[cat, *(c[k] for k in DQ_COLUMNS)] for cat, c in sorted(cats.items())]
    out.append(["**Total**", *(f"**{total[k]}**" for k in DQ_COLUMNS)])
    return out


def _pct(value) -> str:
    return "" if value is None else f"{float(value):.2f}%"


def render(data: dict[str, Rows], run: dict[str, str] | None = None) -> str:
    run = run or {}
    attrition = data["cohort_attrition"]
    cohort_n = attrition[-1]["persons"] if attrition else 0
    dq = data["dq_results"]
    failed = [r for r in dq if _dq_status(r) == "fail"]
    src = data["cdm_source"][0] if data["cdm_source"] else {}
    # The checksum the load recorded, not the pin in the code (they match unless someone
    # loaded other files by hand).
    sha = next(
        (r["source_sha256"] for r in data["etl_load_log"] if r.get("source_sha256")),
        GIBLEED.sha256,
    )

    parts = [
        "# Paediatric asthma cohort: run report",
        "",
        "Generated by the pipeline from **synthetic** data (Synthea, via OHDSI Eunomia "
        "GiBleed). The numbers describe simulated patients and say nothing about real ones.",
        "",
        _table(
            ["", ""],
            [
                ["Generated", run.get("generated_at", "")],
                ["Run", run.get("run", "")],
                ["Dataset", f"{GIBLEED.name}, sha256 `{sha[:12]}…` ({GIBLEED.licence})"],
                ["Source", f"{src.get('cdm_source_name', '')}, {src.get('cdm_etl_reference', '')}"],
                [
                    "Source CDM / vocabulary",
                    f"{src.get('cdm_version', '')} / "
                    f"{src.get('vocabulary_version', '')}, loaded as CDM v5.4",
                ],
                ["Persons in the cohort", f"**{_n(cohort_n)}**"],
            ],
        ),
        "",
        "## Attrition",
        "",
        "Definition: [docs/cohort_definition.md](../docs/cohort_definition.md).",
        "",
        _table(
            ["Step", "Rule", "Persons", "Removed", "% of database"],
            [
                [
                    r["step"],
                    r["description"],
                    _n(r["persons"]),
                    _n(r["removed"]),
                    _num(r["pct_of_database"], 2),
                ]
                for r in attrition
            ],
            "rlrrr",
        ),
        "",
        "## Table 1: cohort characteristics",
        "",
        "Variables: [docs/variables.md](../docs/variables.md).",
        "",
        _table(
            ["Characteristic", f"Cohort (N = {_n(cohort_n)})"],
            table1_rows(data["cohort_table1"]),
            "lr",
        ),
        "",
        "## Data quality checks",
        "",
        f"{len(dq)} checks ([docs/data_quality.md](../docs/data_quality.md)). A check passes "
        "when the share of violating rows is at or below its threshold. Error-level failures "
        "stop the pipeline; warn-level failures are reported here. A check with no rows to "
        "evaluate (for example checks against death records, when there are none) is *not "
        "evaluable*: it says nothing about the data either way.",
        "",
        _table(
            ["Category", "Checks", "Passed", "Failed (error)", "Failed (warn)", "Not evaluable"],
            dq_summary(dq),
            "lrrrrr",
        ),
        "",
    ]
    if failed:
        parts += [
            "Failed checks:",
            "",
            _table(
                [
                    "#",
                    "Check",
                    "Table.field",
                    "Severity",
                    "Violating rows",
                    "Rows",
                    "%",
                    "Threshold",
                ],
                [
                    [
                        r["check_number"],
                        r["check_id"],
                        f"{r['cdm_table']}.{r['cdm_field']}",
                        r["severity"],
                        _n(r["num_violated_rows"]),
                        _n(r["num_denominator_rows"]),
                        _pct(r["pct_violated"]),
                        _pct(r["threshold_pct"]),
                    ]
                    for r in failed
                ],
                "rlllrrrr",
            ),
            "",
        ]
    parts += [
        "<details><summary>All checks</summary>",
        "",
        _table(
            [
                "#",
                "Category",
                "Check",
                "Table.field",
                "Severity",
                "Violating",
                "Rows",
                "%",
                "Result",
            ],
            [
                [
                    r["check_number"],
                    r["category"],
                    r["check_id"],
                    f"{r['cdm_table']}.{r['cdm_field']}",
                    r["severity"],
                    _n(r["num_violated_rows"]),
                    _n(r["num_denominator_rows"]),
                    _pct(r["pct_violated"]),
                    "**fail**" if _dq_status(r) == "fail" else _dq_status(r),
                ]
                for r in dq
            ],
            "rllllrrrl",
        ),
        "",
        "</details>",
        "",
        "## Coverage",
        "",
        _table(
            ["Metric", "Value"],
            [
                [r["metric"], _num(r["value"], sep="" if _is_calendar_year(r["metric"]) else ",")]
                for r in data["coverage_summary"]
            ],
            "lr",
        ),
        "",
        "## Concept sets",
        "",
        "Items ([dbt/seeds/concept_set_items.csv](../dbt/seeds/concept_set_items.csv)), "
        "resolved with `concept_ancestor` to these concepts:",
        "",
    ]
    members: dict[str, list[str]] = {}
    for r in data["concept_sets"]:
        name = r.get("concept_name") or "(not in the concept table)"
        members.setdefault(r["concept_set"], []).append(f"{r['concept_id']} {name}")
    parts += [
        _table(
            ["Concept set", "Members"], [[k, "<br>".join(v)] for k, v in sorted(members.items())]
        ),
        "",
    ]
    fed = data.get("federated_summary") or []
    if fed:
        parts += [
            "## Federated-style demo (simulation)",
            "",
            "The same dbt models ran unchanged on two site schemas, each holding half of the "
            "persons (split by `person_id` parity). Each site exported only aggregate counts: "
            "counts below the minimum cell size were hidden and all others rounded (to the "
            "nearest 5 by default), so subtracting one exported count from another gives a "
            "range, not a small number. The coordinator added up the exports, so its totals "
            "are approximate. This simulates the pattern; it is not federated infrastructure "
            "([docs/federated.md](../docs/federated.md)).",
            "",
            _table(
                ["Line", "Site A", "Site B", "Total"],
                [
                    [
                        (f"{r['section']}: " if r["section"] else "") + r["label"],
                        "hidden" if r["site_a_suppressed"] else _n(r["site_a_n"]),
                        "hidden" if r["site_b_suppressed"] else _n(r["site_b_n"]),
                        "n/a"
                        if r["total_n"] is None
                        else _n(r["total_n"])
                        if r["total_n"] == 0
                        else f"≈ {_n(r['total_n'])}",
                    ]
                    for r in fed
                ],
                "lrrr",
            ),
            "",
        ]
    parts += [
        "## Load",
        "",
        _table(
            ["CDM table", "Rows", "Fields (v5.4)", "Source fields dropped", "Cast failures"],
            [
                [
                    r["table_name"],
                    _n(r["rows_loaded"]),
                    r["cdm_fields"],
                    ", ".join(r.get("dropped_source_fields") or []) or "-",
                    r["cast_failure_count"],
                ]
                for r in data["etl_load_log"]
            ],
            "lrrlr",
        ),
        "",
    ]
    return "\n".join(parts)


def _spark_query(spark) -> Callable[[str], Rows]:
    return lambda sql: [r.asDict() for r in spark.sql(sql).collect()]


def _duckdb_query(path: Path) -> Callable[[str], Rows]:
    import duckdb

    con = duckdb.connect(str(path))

    def query(sql: str) -> Rows:
        cur = con.execute(sql)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]

    return query


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--catalog", default="workspace")
    parser.add_argument("--results-schema", default="omop_results")
    parser.add_argument("--cdm-schema", default="omop_cdm")
    parser.add_argument("--duckdb", type=Path, help="read a local DuckDB file instead of Spark")
    parser.add_argument("--run", default="", help="run identifier to print in the report")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)

    if args.duckdb:
        query = _duckdb_query(args.duckdb)
        schemas = {"results": args.results_schema, "cdm": args.cdm_schema}
    else:
        from omop_cohort.spark import get_spark

        query = _spark_query(get_spark())
        schemas = {
            "results": f"`{args.catalog}`.`{args.results_schema}`",
            "cdm": f"`{args.catalog}`.`{args.cdm_schema}`",
        }
    data = read_tables(query, schemas)
    run = {
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "run": args.run,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(data, run))
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
