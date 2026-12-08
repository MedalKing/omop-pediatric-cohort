-- The coordinator's view: each site's exported counts side by side, and their sum when
-- neither site hid the count. Built only from the sites' site_export tables. The
-- exports are rounded, so the totals are approximate (each site's count is off by at
-- most rounding_base / 2). A line that a site does not export at all (a category nobody
-- there has) counts 0. A site that exports the same line twice fails the test on
-- site_export's key, not here.
with exports as (
    select * from {{ source('site_a', 'site_export') }}
    union all
    select * from {{ source('site_b', 'site_export') }}
),

by_line as (
    select
        kind, sort_order, section, label,
        max(case when site_id = 'site_a' then n end) as a_n,
        coalesce(max(case when site_id = 'site_a' and suppressed then 1 end), 0) = 1 as a_sup,
        max(case when site_id = 'site_b' then n end) as b_n,
        coalesce(max(case when site_id = 'site_b' and suppressed then 1 end), 0) = 1 as b_sup
    from exports
    group by kind, sort_order, section, label
)

select
    kind,
    sort_order,
    section,
    label,
    case when a_sup then null else coalesce(a_n, 0) end as site_a_n,
    a_sup as site_a_suppressed,
    case when b_sup then null else coalesce(b_n, 0) end as site_b_n,
    b_sup as site_b_suppressed,
    case when not a_sup and not b_sup then coalesce(a_n, 0) + coalesce(b_n, 0) end as total_n
from by_line
