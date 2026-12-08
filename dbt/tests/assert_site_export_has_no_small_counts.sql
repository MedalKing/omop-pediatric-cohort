-- Nothing between 1 and min_cell_count - 1 leaves a site, and every other non-zero
-- count is a multiple of rounding_base.
select site_id, kind, label, n
from {{ ref('site_export') }}
where (n > 0 and n < {{ var('min_cell_count') }})
   or (n > 0 and n % {{ var('rounding_base') }} <> 0)
