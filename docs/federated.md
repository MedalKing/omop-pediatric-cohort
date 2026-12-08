# Federated-style demo (a simulation)

In a federated network (OHDSI's network studies, or the European Health Data Space's
secondary use), the same analysis code is sent to each data holder, runs there against
that holder's OMOP CDM, and only aggregate results leave. Person-level data stays put.

This repository **simulates** that pattern inside one Databricks workspace. It is not
federated infrastructure: there is no network, no separate data holders, no access
control between "sites", and both sites come from the same synthetic database.

## What happens

1. **Two sites.** The load task ([load.py](../src/omop_cohort/load.py), `write_sites`)
   splits the persons of the database in two by `person_id` parity and writes each half's
   clinical tables to its own schema (`omop_site_a`, `omop_site_b`), with a full copy of
   the vocabulary, as every OMOP site keeps its own.
2. **The same code at each site.** The dbt task runs the cohort models unchanged on each
   site, with only the schema names changed through dbt variables:

   ```
   dbt build --select tag:cohort --vars '{cdm_schema: omop_site_a, results_schema: omop_site_a_results, site_id: site_a}'
   ```

   Each site's results, including person-level cohort tables, stay in its own results
   schema.
3. **Aggregate export.** Each site's [site_export](../dbt/models/cohort/site_export.sql)
   holds only counts: the attrition steps and the count lines of Table 1. Counts from 1
   to 4 are replaced by null and flagged as suppressed (a common minimum cell size rule;
   the threshold is the dbt variable `min_cell_count`). Medians and quartiles are not
   exported, since they cannot be combined from counts.
4. **Coordinator.** [federated_summary](../dbt/models/federated/federated_summary.sql)
   reads only the two `site_export` tables and adds them up where neither site suppressed
   the count.
5. **Check.** Because the sites are a partition of one database, the sum of their
   attrition counts must equal the pooled run's
   ([assert_federated_sum_matches_pooled](../dbt/tests/assert_federated_sum_matches_pooled.sql)).
   A real network has no pooled data to compare with; this check exists only because it
   is a simulation.

## What a real deployment would add

Separate infrastructure per data holder, with the analysis package distributed and
approved rather than run by one person; each site's own ETL to OMOP and its own data
quality review before results are trusted; agreed vocabulary versions across sites;
governance for which aggregates may leave; and tools built for it (for example OHDSI's
Strategus/Arachne, or a trusted research environment). Differences between sites in
coding practice and population would also have to be examined, which a random split of
one synthetic database cannot show.
