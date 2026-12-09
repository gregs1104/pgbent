-- Top Complete Block Check (CBC) cells by peak disk throughput.
-- Two listings:
-- highest total (read+write), then highest write — 20 rows each.
--
-- IO worker columns: io_method plus io_min_workers / io_max_workers.
-- PG18's single io_workers value is coalesced into both min and max so
-- one report covers every major.
--
-- Excludes indexed select (t06) and peaks under 100 MB/s so top-N stays meaningful.
--
-- Per second, each disk device contributes read + write MB/s (Linux
-- <dev>_rMB/s + <dev>_wMB/s; Mac iostat's single combined disk0_MB/s). The cell
-- peak is the best second on its busiest device, so idle disks and members of
-- the same array never add together.
--
-- peak_watts is the cell's peak PkgWatt and is required, as in the other
-- best-cell reports: cells without package power (older runs, or runs where
-- the collector did not capture data) are excluded.
--
-- busy_pct (100 - idle), sys_pct and aqu_sz (busiest device) are whole-test
-- averages. They show whether a stage is CPU-bound (busy near 100, sys_pct
-- climbing) or drive-bound (aqu_sz growing). NULL aqu_sz on the Mac.
--
-- wal_level / fsync are the durability profile (fast vs durable), and
-- w_p_g / p_m_w are max_parallel_workers_per_gather / _maintenance_workers.
-- All come from test_settings, so every row says what it was run with.
--
--   psql -d results -f reports/cbc-best.sql

CREATE TEMP VIEW cbc_best AS
WITH dev_sec AS (
  SELECT
    t.server, t.set, t.test, t.scale, t.script, t.clients,
    substring(t.server_version FROM 'PostgreSQL ([0-9]+)') AS ver,
    d.collected,
    regexp_replace(d.metric, '_[rw]MB/s$', '') AS dev,
    max(CASE WHEN d.metric LIKE '%\_rMB/s' THEN d.value END) AS r,
    max(CASE WHEN d.metric LIKE '%\_wMB/s' THEN d.value END) AS w,
    max(CASE WHEN d.metric = 'disk0_MB/s' THEN d.value END) AS combined
  FROM tests t
  JOIN test_metrics_data d
    ON d.server = t.server
   AND d.test = t.test
  WHERE t.script LIKE 'cbc%'
    AND (d.metric LIKE '%\_rMB/s' OR d.metric LIKE '%\_wMB/s' OR d.metric = 'disk0_MB/s')
  GROUP BY
    t.server, t.set, t.test, t.scale, t.script, t.clients, ver, d.collected,
    regexp_replace(d.metric, '_[rw]MB/s$', '')
),
per_test AS (
  SELECT
    server, set, test, scale, script, clients, ver,
    max(r) AS max_read_mbps,
    max(w) AS max_write_mbps,
    max(coalesce(combined, coalesce(r, 0) + coalesce(w, 0))) AS max_total_mbps
  FROM dev_sec
  GROUP BY server, set, test, scale, script, clients, ver
),
power AS (
  SELECT
    t.server, t.test,
    max(d.value) AS peak_watts
  FROM tests t
  JOIN test_metrics_data d
    ON d.server = t.server
   AND d.test = t.test
  WHERE t.script LIKE 'cbc%'
    AND d.metric = 'PkgWatt'
  GROUP BY t.server, t.test
),
best_dev AS (
  SELECT DISTINCT ON (server, test) server, test, dev
  FROM (
    SELECT
      server, test, dev,
      max(coalesce(combined, coalesce(r, 0) + coalesce(w, 0))) AS pk
    FROM dev_sec
    GROUP BY server, test, dev
  ) x
  ORDER BY server, test, pk DESC
),
cpu AS (
  SELECT
    b.server, b.test,
    round((100 - avg(d.value) FILTER (WHERE d.metric = 'id'))::numeric, 0) AS busy_pct,
    round(avg(d.value) FILTER (WHERE d.metric = 'sy')::numeric, 0) AS sys_pct,
    round(avg(d.value) FILTER (WHERE d.metric = b.dev || '_aqu-sz')::numeric, 1) AS aqu_sz
  FROM best_dev b
  JOIN test_metrics_data d
    ON d.server = b.server
   AND d.test = b.test
  GROUP BY b.server, b.test
),
cfg AS (
  SELECT
    t.server, t.test,
    max(CASE WHEN s.name = 'wal_level' THEN s.setting END) AS wal_level,
    max(CASE WHEN s.name = 'fsync' THEN s.setting END) AS fsync,
    max(CASE WHEN s.name = 'max_parallel_workers_per_gather' THEN s.setting END) AS w_p_g,
    max(CASE WHEN s.name = 'max_parallel_maintenance_workers' THEN s.setting END) AS p_m_w,
    max(CASE WHEN s.name = 'io_method' THEN s.setting END) AS io_method,
    CAST(max(CASE WHEN s.name = 'io_workers' THEN s.numeric_value END) AS int) AS io_workers,
    CAST(max(CASE WHEN s.name = 'io_max_workers' THEN s.numeric_value END) AS int) AS io_max_workers,
    CAST(max(CASE WHEN s.name = 'io_min_workers' THEN s.numeric_value END) AS int) AS io_min_workers
  FROM tests t
  JOIN test_settings s
    ON s.server = t.server
   AND s.test = t.test
  WHERE t.script LIKE 'cbc%'
    AND s.name IN (
      'wal_level',
      'fsync',
      'max_parallel_workers_per_gather',
      'max_parallel_maintenance_workers',
      'io_method',
      'io_workers',
      'io_max_workers',
      'io_min_workers'
    )
  GROUP BY t.server, t.test
),
ranked AS (
  SELECT
    p.*,
    pw.peak_watts,
    u.busy_pct, u.sys_pct, u.aqu_sz,
    c.wal_level, c.fsync, c.w_p_g, c.p_m_w,
    c.io_method,
    coalesce(c.io_max_workers,c.io_workers) AS io_max_workers,
    coalesce(c.io_min_workers,c.io_workers) AS io_min_workers,
    row_number() OVER (
      ORDER BY p.max_total_mbps DESC, p.set DESC, p.test DESC
    ) AS by_total,
    row_number() OVER (
      ORDER BY p.max_write_mbps DESC NULLS LAST, p.set DESC, p.test DESC
    ) AS by_write
  FROM per_test p
  JOIN power pw
    ON pw.server = p.server
   AND pw.test = p.test
  LEFT JOIN cpu u
    ON u.server = p.server
   AND u.test = p.test
  LEFT JOIN cfg c
    ON c.server = p.server
   AND c.test = p.test
  -- Indexed client-ladder (t06) is not a disk-throughput mark; skip it so
  -- top-N is not padded with ~0 MB/s rows. Also drop trivial peaks.
  WHERE p.script NOT LIKE '%iselect%'
    AND p.max_total_mbps >= 100
)
SELECT * FROM ranked;

\echo 'Top 20 total (read+write)'
SELECT
  server, ver, set, test, script, scale, clients,
  round(max_read_mbps)  AS max_read_mbps,
  round(max_write_mbps) AS max_write_mbps,
  round(max_total_mbps) AS max_total_mbps,
  round(peak_watts)     AS peak_watts,
  busy_pct, sys_pct, aqu_sz,
  wal_level, fsync, w_p_g, p_m_w,
  io_method, io_min_workers, io_max_workers
FROM cbc_best
WHERE by_total <= 20
ORDER BY by_total;

\echo 'Top 20 write'
SELECT
  server, ver, set, test, script, scale, clients,
  round(max_read_mbps)  AS max_read_mbps,
  round(max_write_mbps) AS max_write_mbps,
  round(max_total_mbps) AS max_total_mbps,
  round(peak_watts)     AS peak_watts,
  busy_pct, sys_pct, aqu_sz,
  wal_level, fsync, w_p_g, p_m_w,
  io_method, io_min_workers, io_max_workers
FROM cbc_best
WHERE by_write <= 20
ORDER BY by_write;
