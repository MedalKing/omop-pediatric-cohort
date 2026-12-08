from omop_cohort import report


def test_table1_formatting():
    rows = [
        {
            "section": "Cohort",
            "characteristic": "Persons",
            "n": 10,
            "pct": 100.0,
            "median": None,
            "q1": None,
            "q3": None,
        },
        {
            "section": "Age at index, years",
            "characteristic": "Median [IQR]",
            "n": 10,
            "pct": None,
            "median": 3.0,
            "q1": 2.0,
            "q3": 4.5,
        },
        {
            "section": "Calendar year of index",
            "characteristic": "Median [IQR]",
            "n": 10,
            "pct": None,
            "median": 1968.0,
            "q1": 1960.0,
            "q3": 1975.0,
        },
        {
            "section": "Sex",
            "characteristic": "FEMALE",
            "n": 6,
            "pct": 60.0,
            "median": None,
            "q1": None,
            "q3": None,
        },
    ]
    out = report.table1_rows(rows)
    assert out[0] == ["**Persons**", "10"]
    assert out[1][1] == "3 [2, 4.5]"
    assert out[2][1] == "1968 [1960, 1975]"
    assert out[3] == ["**Sex**", ""] and out[4][1] == "6 (60%)"


def test_dq_summary_counts_failures_by_severity():
    dq = [
        {"category": "Conformance", "passed": True, "severity": "error"},
        {"category": "Conformance", "passed": False, "severity": "warn"},
        {"category": "Plausibility", "passed": False, "severity": "error"},
    ]
    out = report.dq_summary(dq)
    assert out[0] == ["Conformance", 2, 1, 0, 1]
    assert out[1] == ["Plausibility", 1, 0, 1, 0]
    assert out[-1] == ["**Total**", "**3**", "**1**", "**1**", "**1**"]
