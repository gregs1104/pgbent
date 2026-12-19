-- CBC platform comparison: best durable GB/s per stage per reference CPU.
--
-- One row per server. Stages that have proven useful on the host chart /
-- write% face: selectr (read), CLUSTER, VACUUM, CTAS. Score is peak GB/s
-- (selectr = max_read; others = max(read, write)). Durable only
-- (wal_level=replica, fsync=on), full CBC @ scale 400.
--
-- Abbey is not in the local submission rebuild yet — VALUES row from host
-- chart sets 38/39 (disk0 combined MB/s → GB/s). Drop the UNION when abbey
-- CBC lands in submission and mac columns fill normally.
--
--   psql -d results -f reports/cbc-platform.sql

\pset null ''

WITH base AS (
  SELECT
    server,
    batch_id,
    script,
    max_read_mbps,
    greatest(coalesce(max_read_mbps, 0), coalesce(max_write_mbps, 0)) AS peak_either
  FROM submission
  WHERE batch LIKE 'Complete Block Check%'
    AND script LIKE 'cbc%'
    AND clients = 1
    AND scale = 400
    AND wal_level = 'replica'
    AND fsync = 'on'
    AND script NOT LIKE '%iselect%'
    AND NOT (
      server = 'siren'
      AND substring(server_ver FROM 'PostgreSQL ([0-9]+)')::int = 18
      AND coalesce(io_max_workers, io_workers) = 12
      AND w_p_g::int = 16
    )
),
staged AS (
  SELECT
    server,
    max(max_read_mbps) FILTER (WHERE script LIKE '%selectr%') / 1000.0 AS selectr,
    max(peak_either) FILTER (WHERE script LIKE '%cluster%') / 1000.0 AS cluster,
    max(peak_either) FILTER (WHERE script LIKE '%vacuum%') / 1000.0 AS vacuum,
    max(peak_either) FILTER (WHERE script LIKE '%ctas%') / 1000.0 AS ctas
  FROM base
  GROUP BY server
),
abbey AS (
  -- Independent durable peaks from abbey sets 38 (brew) / 39 (pg_ctl).
  SELECT
    'abbey'::text AS server,
    6.3::numeric AS selectr,
    5.4::numeric AS cluster,
    1.7::numeric AS vacuum,
    4.8::numeric AS ctas
),
combined AS (
  SELECT * FROM staged
  UNION ALL
  SELECT * FROM abbey
)
SELECT
  CASE server
    WHEN 'siren' THEN 'R5 9600X'
    WHEN 'twilight' THEN 'i5-13600K'
    WHEN 'court' THEN 'NVIDIA P4242'
    WHEN 'abbey' THEN 'Apple M4 Max Studio'
    ELSE server
  END AS cpu,
  server,
  round(selectr::numeric, 1) AS selectr,
  round(cluster::numeric, 1) AS cluster,
  round(vacuum::numeric, 1) AS vacuum,
  round(ctas::numeric, 1) AS ctas
FROM combined
ORDER BY selectr DESC;
