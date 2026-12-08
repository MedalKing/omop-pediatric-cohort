-- Concept sets resolved against the vocabulary, as ATLAS does: each item, plus its
-- descendants (concept_ancestor) when include_descendants is true, minus the excluded
-- items. One row per concept set and member concept.
with items as (
    select * from {{ ref('concept_set_items') }}
),

expanded as (
    select i.concept_set, i.concept_id as item_concept_id, i.is_excluded,
           i.concept_id as concept_id
    from items as i
    union
    select i.concept_set, i.concept_id, i.is_excluded, ca.descendant_concept_id
    from items as i
    inner join {{ source('cdm', 'concept_ancestor') }} as ca
        on ca.ancestor_concept_id = i.concept_id
    where i.include_descendants
),

excluded as (
    select distinct concept_set, concept_id from expanded where is_excluded
)

select distinct e.concept_set, e.concept_id, c.concept_name, c.vocabulary_id, c.domain_id
from expanded as e
left join excluded as x on x.concept_set = e.concept_set and x.concept_id = e.concept_id
left join {{ source('cdm', 'concept') }} as c on c.concept_id = e.concept_id
where not e.is_excluded
  and x.concept_id is null
