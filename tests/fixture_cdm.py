"""A tiny hand-made OMOP CDM, written as CSV files laid out like the GiBleed export.

Ten persons, each built to test one cohort rule. The expected attrition is
10 -> 9 -> 8 -> 6 -> 5 -> 4 -> 3, and the cohort is persons 1, 6 and 9:

  1  in:  asthma at age 5; baseline atopic dermatitis; ICS, SABA and an inpatient
          visit in follow-up
  2  out: first asthma diagnosis at age 22 (age rule)
  3  out: childhood asthma at age 0, 184 days after birth (prior observation rule)
  4  out: observation ends 181 days after the index date (post observation rule)
  5  out: cystic fibrosis before the asthma diagnosis (exclusion)
  6  in:  "Childhood asthma" (a descendant of Asthma) first, then "Asthma"; baseline
          seasonal allergic rhinitis (a descendant of Allergic rhinitis, which is in
          concept_ancestor only); prednisone and an emergency visit in follow-up
  7  out: asthma recorded after the observation period ended (in-observation rule)
  8  no asthma: otitis media, and one condition record with concept_id 0
  9  in:  asthma the day before the 18th birthday (age 17); cystic fibrosis after the
          index date does not exclude
 10  out: asthma on the 18th birthday (age 18)
"""

from __future__ import annotations

import csv
from pathlib import Path

from omop_cohort import cdm

PERSONS = [
    # person_id, gender_concept_id, birth date, observation period
    (1, 8532, "2000-01-01", "2000-01-01", "2015-12-31"),
    (2, 8507, "1990-01-01", "1990-01-01", "2020-12-31"),
    (3, 8532, "2005-03-01", "2005-03-01", "2015-12-31"),
    (4, 8507, "2000-01-01", "2000-01-01", "2008-06-30"),
    (5, 8532, "2001-01-01", "2001-01-01", "2015-12-31"),
    (6, 8507, "2002-01-01", "2002-01-01", "2015-12-31"),
    (7, 8532, "2000-01-01", "2000-01-01", "2006-12-31"),
    (8, 8507, "2003-01-01", "2003-01-01", "2015-12-31"),
    (9, 8532, "1990-06-15", "1990-06-15", "2020-12-31"),
    (10, 8507, "1990-06-15", "1990-06-15", "2020-12-31"),
]

ASTHMA, CHILDHOOD_ASTHMA, CF = 317009, 4051466, 441267
CONDITIONS = [
    # person_id, concept_id, date
    (1, 133834, "2003-01-01"),
    (1, ASTHMA, "2005-06-01"),
    (2, ASTHMA, "2012-03-01"),
    (3, CHILDHOOD_ASTHMA, "2005-09-01"),
    (4, ASTHMA, "2008-01-01"),
    (5, CF, "2002-01-01"),
    (5, ASTHMA, "2006-01-01"),
    (6, 4280726, "2007-05-01"),
    (6, CHILDHOOD_ASTHMA, "2008-02-01"),
    (6, ASTHMA, "2010-01-01"),
    (7, ASTHMA, "2008-01-01"),
    (8, 372328, "2005-01-01"),
    (8, 0, "2006-01-01"),
    (9, ASTHMA, "2008-06-14"),
    (9, CF, "2010-01-01"),
    (10, ASTHMA, "2008-06-15"),
]

DRUGS = [
    (1, 40169216, "2005-06-01"),  # fluticasone inhaler
    (1, 1154615, "2005-06-01"),  # albuterol inhaler
    (6, 1551192, "2008-03-01"),  # prednisone tablet
    (9, 40169216, "2012-01-01"),  # outside follow-up
]

VISITS = [
    (1, 9201, "2005-09-01", "2005-09-03"),
    (6, 9203, "2008-05-01", "2008-05-01"),
]

CONCEPTS = [
    # concept_id, name, domain, vocabulary, class, standard, code
    (317009, "Asthma", "Condition", "SNOMED", "Clinical Finding", "S", "195967001"),
    (4051466, "Childhood asthma", "Condition", "SNOMED", "Clinical Finding", "S", "233678006"),
    (441267, "Cystic fibrosis", "Condition", "SNOMED", "Clinical Finding", "S", "190905008"),
    (133834, "Atopic dermatitis", "Condition", "SNOMED", "Clinical Finding", "S", "24079001"),
    (
        4280726,
        "Seasonal allergic rhinitis",
        "Condition",
        "SNOMED",
        "Clinical Finding",
        "S",
        "367498001",
    ),
    (372328, "Otitis media", "Condition", "SNOMED", "Clinical Finding", "S", "65363002"),
    (260139, "Acute bronchitis", "Condition", "SNOMED", "Clinical Finding", "S", "10509002"),
    (255848, "Pneumonia", "Condition", "SNOMED", "Clinical Finding", "S", "233604007"),
    (1149380, "fluticasone", "Drug", "RxNorm", "Ingredient", "S", "41126"),
    (40169216, "fluticasone inhaler", "Drug", "RxNorm", "Quant Clinical Drug", "S", "895994"),
    (1154343, "Albuterol", "Drug", "RxNorm", "Ingredient", "S", "435"),
    (1154615, "albuterol inhaler", "Drug", "RxNorm", "Quant Clinical Drug", "S", "745679"),
    (1551099, "Prednisone", "Drug", "RxNorm", "Ingredient", "S", "8640"),
    (1551192, "Prednisone 5 MG Oral Tablet", "Drug", "RxNorm", "Clinical Drug", "S", "312617"),
    (9201, "Inpatient Visit", "Visit", "Visit", "Visit", "S", "IP"),
    (9203, "Emergency Room Visit", "Visit", "Visit", "Visit", "S", "ER"),
    (8507, "MALE", "Gender", "Gender", "Gender", "S", "M"),
    (8532, "FEMALE", "Gender", "Gender", "Gender", "S", "F"),
]

# (ancestor, descendant, min levels); every concept is also its own ancestor (level 0).
ANCESTRY = [
    (ASTHMA, CHILDHOOD_ASTHMA, 1),
    (257007, 4280726, 1),  # Allergic rhinitis -> Seasonal allergic rhinitis
    (1149380, 40169216, 1),
    (1154343, 1154615, 1),
    (1551099, 1551192, 1),
]

EXPECTED_ATTRITION = [10, 9, 8, 6, 5, 4, 3]
EXPECTED_COHORT = {1, 6, 9}


def tables() -> dict[str, list[dict]]:
    """Rows per CDM table, as dicts of lower-case field name -> text."""
    t: dict[str, list[dict]] = {name: [] for name in cdm.CDM_TABLES}
    for pid, gender, birth, op_start, op_end in PERSONS:
        y, m, d = birth.split("-")
        t["person"].append(
            {
                "person_id": pid,
                "gender_concept_id": gender,
                "year_of_birth": y,
                "month_of_birth": int(m),
                "day_of_birth": int(d),
                "birth_datetime": f"{birth}T00:00:00Z",
                "race_concept_id": 0,
                "ethnicity_concept_id": 0,
                "race_source_value": "white",
            }
        )
        t["observation_period"].append(
            {
                "observation_period_id": pid,
                "person_id": pid,
                "observation_period_start_date": op_start,
                "observation_period_end_date": op_end,
                "period_type_concept_id": 44814724,
            }
        )
    for i, (pid, concept, date) in enumerate(CONDITIONS, start=1):
        t["condition_occurrence"].append(
            {
                "condition_occurrence_id": i,
                "person_id": pid,
                "condition_concept_id": concept,
                "condition_start_date": date,
                "condition_type_concept_id": 32020,
            }
        )
    for i, (pid, concept, date) in enumerate(DRUGS, start=1):
        t["drug_exposure"].append(
            {
                "drug_exposure_id": i,
                "person_id": pid,
                "drug_concept_id": concept,
                "drug_exposure_start_date": date,
                "drug_exposure_end_date": date,
                "drug_type_concept_id": 38000177,
            }
        )
    for i, (pid, concept, start, end) in enumerate(VISITS, start=1):
        t["visit_occurrence"].append(
            {
                "visit_occurrence_id": i,
                "person_id": pid,
                "visit_concept_id": concept,
                "visit_start_date": start,
                "visit_end_date": end,
                "visit_type_concept_id": 44818517,
            }
        )
    t["measurement"].append(
        {
            "measurement_id": 1,
            "person_id": 1,
            "measurement_concept_id": 0,
            "measurement_date": "2005-06-01",
            "measurement_type_concept_id": 5001,
            "value_as_number": "1.5",
            # A CDM v5.5 field that v5.4 does not have: the loader drops it.
            "value_as_source_concept_id": 0,
        }
    )
    for cid, name, domain, vocab, cls, std, code in CONCEPTS:
        t["concept"].append(
            {
                "concept_id": cid,
                "concept_name": name,
                "domain_id": domain,
                "vocabulary_id": vocab,
                "concept_class_id": cls,
                "standard_concept": std,
                "concept_code": code,
                "valid_start_date": "1970-01-01",
                "valid_end_date": "2099-12-31",
            }
        )
        t["concept_ancestor"].append(
            {
                "ancestor_concept_id": cid,
                "descendant_concept_id": cid,
                "min_levels_of_separation": 0,
                "max_levels_of_separation": 0,
            }
        )
    for anc, desc, level in ANCESTRY:
        t["concept_ancestor"].append(
            {
                "ancestor_concept_id": anc,
                "descendant_concept_id": desc,
                "min_levels_of_separation": level,
                "max_levels_of_separation": level,
            }
        )
    for vocab in ("SNOMED", "RxNorm", "Visit", "Gender"):
        t["vocabulary"].append(
            {"vocabulary_id": vocab, "vocabulary_name": vocab, "vocabulary_concept_id": 0}
        )
    t["cdm_source"].append(
        {
            "cdm_source_name": "fixture",
            "cdm_source_abbreviation": "fixture",
            "cdm_holder": "tests",
            "source_release_date": "2020-01-01",
            "cdm_release_date": "2020-01-01",
            "cdm_version": "v5.4",
            "cdm_version_concept_id": 756265,
            "vocabulary_version": "fixture",
        }
    )
    return t


def write(directory: Path, overrides: dict[str, list[dict]] | None = None) -> Path:
    """Write one CSV per table: upper-case headers, every value quoted, like GiBleed."""
    directory.mkdir(parents=True, exist_ok=True)
    data = tables()
    data.update(overrides or {})
    for table, rows in data.items():
        names = [f.name for f in cdm.table_fields(table)]
        extra = sorted({k for r in rows for k in r} - set(names))
        with (directory / f"{table}.csv").open("w", newline="") as f:
            w = csv.writer(f, quoting=csv.QUOTE_ALL, lineterminator="\n")
            w.writerow([n.upper() for n in names + extra])
            for r in rows:
                w.writerow(["" if r.get(n) is None else r.get(n) for n in names + extra])
    return directory
