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
   dbt build --select tag:cohort --indirect-selection cautious \
     --vars '{cdm_schema: omop_site_a, results_schema: omop_site_a_results, site_id: site_a}'
   ```

   `--indirect-selection cautious` keeps dbt from also running the coordinator's tests,
   which need both sites' results.

   Each site's results, including person-level cohort tables, stay in its own results
   schema.
3. **Aggregate export.** Each site's [site_export](../dbt/models/cohort/site_export.sql)
   holds only counts: the attrition steps and the count lines of Table 1, with
   disclosure control applied (next section). Medians and quartiles are not exported,
   since they cannot be combined from counts.
4. **Coordinator.** [federated_summary](../dbt/models/federated/federated_summary.sql)
   reads only the two `site_export` tables and adds them up where neither site hid the
   count. Because the site counts are rounded, the totals are approximate.
5. **Check.** Because the sites are a partition of one database, the sum of their
   attrition and Table 1 counts must equal the pooled run's within the rounding error
   (at most 2 per site with rounding to 5)
   ([assert_federated_sum_matches_pooled](../dbt/tests/assert_federated_sum_matches_pooled.sql)).
   A real network has no pooled data to compare with; this check exists only because it
   is a simulation.

## Disclosure control: hiding is not enough

The first version only hid counts from 1 to 4. That is not enough, because exported
counts can be subtracted from each other. If a site exports 50 persons after step 5 and
48 after step 6, anyone can see that the step-6 exclusion removed 2 persons, a small
number that was never exported as such. The same works between Table 1 lines that add up
to a known total (female + male = persons).

Two standard answers:

- **Secondary suppression**: also hide enough other counts that no hidden count can be
  worked out. For a chain of attrition steps and several Table 1 breakdowns this cascades:
  tried here, it hid nearly every line at both sites.
- **Rounding** (used here, following the approach OpenSAFELY's output checking takes):
  every exported count is first checked against the minimum cell size (counts from 1 to
  `min_cell_count` − 1 are hidden), and every other count is rounded to the nearest
  `rounding_base` (5). Zero stays zero. A difference between two rounded counts is then
  uncertain by up to ±4, so 50 and 48 are exported as 50 and 50, and no small difference
  can be read off.

Both parameters are dbt variables (`min_cell_count`, `rounding_base`). Each export row
says how it was treated (`suppression`: `none` for zero, `primary` for hidden, `rounded`).

This is a demonstration of the principle, not a disclosure control policy. In Finland,
secondary use of health data under the Act on the Secondary Use of Health and Social Data
(552/2019) goes through Findata's secure environment, where the permit authority reviews
outputs before release and its rules, not a dbt variable, decide what may leave. The
practical lesson carries over: design results so that they pass that review, which means
small cells and differences between published figures have to be thought about from the
start.

## What a real deployment would add

Separate infrastructure per data holder, with the analysis package distributed and
approved rather than run by one person; each site's own ETL to OMOP and its own data
quality review before results are trusted; agreed vocabulary versions across sites;
governance for which aggregates may leave; and tools built for it (for example OHDSI's
Strategus/Arachne, or a trusted research environment). Differences between sites in
coding practice and population would also have to be examined, which a random split of
one synthetic database cannot show.
