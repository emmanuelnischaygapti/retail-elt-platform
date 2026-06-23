-- dim_date.sql
-- Date dimension covering 2020-01-01 to 2029-12-31 (3,653 rows).
--
-- Generated entirely in SQL using Snowflake's GENERATOR() table function —
-- no CSV seed file needed. This is the standard Snowflake pattern.
--
-- Materialized as a table (set in dbt_project.yml for marts layer) so
-- BI tools can join to it efficiently without recomputing on every query.

with date_spine as (
    select
        dateadd(day, seq4(), '2020-01-01'::date) as full_date
    from table(generator(rowcount => 3653))
    where dateadd(day, seq4(), '2020-01-01'::date) <= '2029-12-31'::date
),

enriched as (
    select
        -- Integer key: YYYYMMDD — joins cleanly to date columns in fact tables
        to_char(full_date, 'YYYYMMDD')::int     as date_id,
        full_date,
        year(full_date)                          as year,
        quarter(full_date)                       as quarter,
        month(full_date)                         as month_num,
        monthname(full_date)                     as month_name,
        weekofyear(full_date)                    as week_of_year,
        dayofyear(full_date)                     as day_of_year,
        day(full_date)                           as day_of_month,
        -- Snowflake: 0=Sunday … 6=Saturday
        dayofweek(full_date)                     as day_of_week,
        dayname(full_date)                       as day_name,
        case
            when dayofweek(full_date) in (0, 6) then true
            else false
        end                                      as is_weekend,
        -- Human-readable label for BI axis labels
        to_char(full_date, 'Mon YYYY')           as month_year_label
    from date_spine
)

select * from enriched
