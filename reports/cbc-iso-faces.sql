-- CBC iso-face cells from local submission (no farm SSH, no metrics re-scan).
--
-- One high-score row per server × Ver/W/G × durability × stage.
-- Full CBC @ scale 400, one client. Read = max_read_mbps; CLUSTER / VACUUM /
-- CTAS = max(read, write). Durability ticks: replica/on and minimal/off.
--
--   psql -d results -f reports/cbc-iso-faces.sql
--   MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-faces.py
--   MPLBACKEND=Agg .venv-graph/bin/python reports/cbc-iso-faces.py --server court

\pset null ''

WITH base AS (
  SELECT
    server,
    cpu,
    batch_id AS set,
    format(
      '%s/%s/%s',
      substring(server_ver FROM 'PostgreSQL ([0-9]+)')::int,
      coalesce(io_max_workers::text, io_workers::text, '-'),
      w_p_g::int
    ) AS vwg,
    CASE
      WHEN wal_level = 'minimal' AND fsync = 'off' THEN 'minimal/off'
      WHEN wal_level = 'replica' AND fsync = 'on' THEN 'replica/on'
      ELSE wal_level || '/' || fsync
    END AS dur,
    CASE
      WHEN script LIKE '%selectr%' THEN 'selectr'
      WHEN script LIKE '%cluster%' THEN 'cluster'
      WHEN script LIKE '%vacuum%' THEN 'vacuum'
      WHEN script LIKE '%t00-ctas%' THEN 'ctas'
    END AS stage,
    CASE
      WHEN script LIKE '%selectr%' THEN max_read_mbps
      ELSE greatest(coalesce(max_read_mbps, 0), coalesce(max_write_mbps, 0))
    END AS mbps
  FROM submission
  WHERE batch LIKE 'Complete Block Check%'
    AND script LIKE 'cbc%'
    AND clients = 1
    AND scale = 400
    AND script NOT LIKE '%iselect%'
    AND script NOT LIKE '%select-max%'
)
SELECT
  server,
  cpu,
  vwg,
  dur,
  stage,
  round((max(mbps) / 1000.0)::numeric, 1) AS gbs,
  (array_agg(set ORDER BY mbps DESC NULLS LAST))[1] AS set
FROM base
WHERE stage IS NOT NULL
GROUP BY server, cpu, vwg, dur, stage
ORDER BY server, vwg, dur, stage;
