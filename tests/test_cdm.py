from omop_cohort import cdm


def test_every_table_has_its_v54_fields():
    for table in cdm.CDM_TABLES:
        assert cdm.table_fields(table), table
    person = [f.name for f in cdm.table_fields("person")]
    assert person[0] == "person_id" and len(person) == 18
    # CDM v5.4 names, not the v5.3 ones.
    visit = {f.name for f in cdm.table_fields("visit_occurrence")}
    assert {"admitted_from_concept_id", "discharged_to_concept_id"} <= visit


def test_kinds_and_keys():
    fields = {f.name: f for f in cdm.table_fields("condition_occurrence")}
    assert fields["condition_occurrence_id"].primary_key
    assert fields["person_id"].fk_table == "person"
    assert fields["condition_start_date"].kind == "date"
    assert fields["condition_start_datetime"].kind == "datetime"
    assert fields["condition_source_value"].kind == "string"
    assert fields["condition_start_date"].required
    assert not fields["condition_end_date"].required
