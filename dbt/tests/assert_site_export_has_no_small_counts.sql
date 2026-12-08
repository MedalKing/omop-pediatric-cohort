-- Nothing between 1 and min_cell_count - 1 leaves a site.
select site_id, kind, label, n
from {{ ref('site_export') }}
where n > 0 and n < {{ var('min_cell_count') }}
