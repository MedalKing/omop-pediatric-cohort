-- One exported row per line, so the coordinator never has to choose between two.
select kind, sort_order, section, label, count(*) as rows_
from {{ ref('site_export') }}
group by kind, sort_order, section, label
having count(*) > 1
