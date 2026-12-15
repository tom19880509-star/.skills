-- Independent DuckDB check for the supplied, already cleaned NZD fixture.
-- Read identifiers as strings. Run from the extracted toolkit directory.
WITH awards AS (
    SELECT ref, supplier, CAST(NZD AS DECIMAL(18,2)) AS amount
    FROM read_csv('examples/awards.csv', all_varchar = true, header = true)
    WHERE ends_with(upper(ref), 'TPS')
), grouped AS (
    SELECT supplier, sum(amount) AS value_nzd, count(*) AS n
    FROM awards WHERE amount >= 295000 AND amount < 300000
    GROUP BY supplier
)
SELECT sum(n) AS rows_in_band, count(*) AS labels,
       round(sum(value_nzd * value_nzd) / nullif(sum(value_nzd) * sum(value_nzd), 0), 6) AS hhi
FROM grouped;
