{{ config(indexes=[{'columns': ['date_sk'], 'unique': True}]) }}

-- dibuat dengan generate_series, bukan dari OLTP; dipakai role-playing
-- (purchase, approved, carrier, delivered, estimated). date_sk = -1 → unknown member.
select to_char(d, 'YYYYMMDD')::int         as date_sk,
       d::date                             as date,
       extract(year    from d)::int        as year,
       extract(quarter from d)::int        as quarter,
       extract(month   from d)::int        as month,
       to_char(d, 'Mon')                   as month_name,
       extract(week    from d)::int        as iso_week,
       extract(isodow  from d)::int        as day_of_week,
       extract(isodow  from d) in (6, 7)   as is_weekend
from generate_series(date '2016-01-01', date '2030-12-31', interval '1 day') as d
union all
select -1, null, null, null, null, 'unknown', null, null, null
