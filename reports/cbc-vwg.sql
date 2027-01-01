-- CBC Ver/W/G score matrix from submission (no metrics re-scan).
--
-- Rows: Ver/W/G label (major / io workers / gather), sorted v then w then g.
-- Pre-AIO majors show "-" for workers.
-- Columns: read / cluster / vacuum GB/s for court, siren, twilight, mac
-- (12 score columns; mac empty until Darwin CBC lands). Sparse cells stay NULL.
--
-- Source filter: durable full CBC @ scale 400 (Complete Block Check batches).
-- Peak pick: best selectr batch per server×Ver/W/G (high-score), keep that
-- batch's cluster/vacuum. Read = max_read_mbps; cluster/vacuum = max(read,write).
-- High-score exclusions: siren gather-16 cells whose tests were removed
-- because max_parallel_workers stayed 8. Court 18/12/16 remains.
--
--   psql -d results -f reports/cbc-vwg.sql

\pset null ''

WITH base AS (
  SELECT
    server,
    batch_id,
    substring(server_ver FROM 'PostgreSQL ([0-9]+)')::int AS ver,
    coalesce(io_max_workers, io_workers) AS w,
    w_p_g::int AS g,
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
    AND server IN ('court', 'siren', 'twilight', 'mac')
),
staged AS (
  SELECT
    server, batch_id, ver, w, g,
    max(max_read_mbps) FILTER (WHERE script LIKE '%selectr%') AS read_mbps,
    max(peak_either) FILTER (WHERE script LIKE '%cluster%') AS cluster_mbps,
    max(peak_either) FILTER (WHERE script LIKE '%vacuum%') AS vacuum_mbps
  FROM base
  GROUP BY 1, 2, 3, 4, 5
  HAVING max(max_read_mbps) FILTER (WHERE script LIKE '%selectr%') IS NOT NULL
     AND max(peak_either) FILTER (WHERE script LIKE '%cluster%') IS NOT NULL
),
picked AS (
  SELECT DISTINCT ON (server, ver, w, g)
    server, ver, w, g, batch_id, read_mbps, cluster_mbps, vacuum_mbps
  FROM staged
  WHERE NOT (
    server = 'siren'
    AND g = 16
  )
  ORDER BY server, ver, w NULLS FIRST, g, read_mbps DESC NULLS LAST
)
SELECT
  format('%s/%s/%s', ver, coalesce(w::text, '-'), g) AS vwg,
  ver,
  w,
  g,
  round((max(read_mbps) FILTER (WHERE server = 'court') / 1000.0)::numeric, 1) AS court_r,
  round((max(cluster_mbps) FILTER (WHERE server = 'court') / 1000.0)::numeric, 1) AS court_c,
  round((max(vacuum_mbps) FILTER (WHERE server = 'court') / 1000.0)::numeric, 1) AS court_v,
  round((max(read_mbps) FILTER (WHERE server = 'siren') / 1000.0)::numeric, 1) AS siren_r,
  round((max(cluster_mbps) FILTER (WHERE server = 'siren') / 1000.0)::numeric, 1) AS siren_c,
  round((max(vacuum_mbps) FILTER (WHERE server = 'siren') / 1000.0)::numeric, 1) AS siren_v,
  round((max(read_mbps) FILTER (WHERE server = 'twilight') / 1000.0)::numeric, 1) AS twilight_r,
  round((max(cluster_mbps) FILTER (WHERE server = 'twilight') / 1000.0)::numeric, 1) AS twilight_c,
  round((max(vacuum_mbps) FILTER (WHERE server = 'twilight') / 1000.0)::numeric, 1) AS twilight_v,
  NULL::numeric AS mac_r,
  NULL::numeric AS mac_c,
  NULL::numeric AS mac_v
FROM picked
GROUP BY ver, w, g
ORDER BY ver, w NULLS FIRST, g;
