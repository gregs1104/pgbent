-- Read/write mix per test, three ways (write % of reads+writes).
--
--   w_pct_read   cluster buffer writes (checkpoint+clean+backend) vs blks_read
--   w_pct_rdhit  same writes vs blks_read + blks_hit (logical fetches)
--   w_pct_ext    buffer writes + relation extends (buffers_extend, PG16+)
--                vs blks_read; double counts buffered extends (CTAS/COPY)
--                that are later written again on eviction, and still misses
--                CREATE INDEX / CLUSTER (smgr bulk write, not in pg_stat_io)
--   w_pct_disk   iostat: avg write MB/s vs avg read MB/s, summed across
--                devices each second (includes WAL and any non-PG traffic)
--   w_pct_data   disk method with wal_written taken off the write side
--
-- Buffer writes are cluster-wide; blks_* are database-level. Bulk paths
-- that skip shared buffers (CREATE INDEX, CLUSTER) do not show up as buffer
-- writes at all. PG17+ rows collected before the benchwarmer pg_stat_io fix
-- hold buffers_alloc in buffers_backend (buffers_alloc = 0) — those rows
-- have no backend writes here; see regress/bgwriter-pg17-backfill.sql.
-- Darwin disk0_MB/s is combined read+write, so the disk columns are NULL there.
-- min_mb filters out cached runs where disk traffic is just background noise.
--
--   psql -d results -v server=court -v set=55 -f reports/rw-ratio.sql

\pset null ''
\if :{?min_mb}
\else
  \set min_mb 1000
\endif

WITH t AS (
  SELECT
    t.server, t.set, t.test, t.script, t.clients, t.scale,
    substring(t.server_version FROM 'PostgreSQL ([0-9]+)')::int AS ver,
    extract(epoch FROM t.end_time - t.start_time)::numeric AS secs,
    t.wal_written,
    nullif(btrim(t.db_disks), '') AS db_disks,
    b.buffers_checkpoint + b.buffers_clean
      + CASE WHEN substring(t.server_version FROM 'PostgreSQL ([0-9]+)')::int >= 17
              AND b.buffers_alloc = 0 THEN 0
             ELSE coalesce(b.buffers_backend, 0) END AS buf_w,
    b.buffers_extend,
    d.blks_read, d.blks_hit
  FROM tests t
  JOIN test_bgwriter b USING (server, test)
  JOIN test_stat_database d USING (server, test)
  WHERE t.server = :'server' AND t.set = :set
),
sec AS (
  SELECT server, test, sec,
    sum(dev_mbps) FILTER (WHERE metric LIKE '%\_rMB/s') AS r,
    sum(dev_mbps) FILTER (WHERE metric LIKE '%\_wMB/s') AS w
  FROM (
    SELECT m.server, m.test, date_trunc('second', m.collected) AS sec, m.metric,
      count(*) AS n, sum(m.value) AS dev_mbps
    FROM test_metrics_data m
    JOIN t USING (server, test)
    WHERE (m.metric LIKE '%\_rMB/s' OR m.metric LIKE '%\_wMB/s')
      AND (t.db_disks IS NULL
           OR split_part(m.metric, '_', 1) = ANY(string_to_array(t.db_disks, ' ')))
    GROUP BY 1, 2, 3, 4
  ) per_dev
  GROUP BY 1, 2, 3
  HAVING max(n) = 1
),
disk AS (
  SELECT server, test, sum(r)::numeric AS r_mb, sum(w)::numeric AS w_mb
  FROM sec GROUP BY 1, 2
)
SELECT
  t.set, t.test, t.script, t.clients, t.scale, t.ver, round(t.secs) AS secs,
  round(100.0 * buf_w / nullif(buf_w + blks_read, 0), 1) AS w_pct_read,
  round(100.0 * buf_w / nullif(buf_w + blks_read + blks_hit, 0), 1) AS w_pct_rdhit,
  round(100.0 * (buf_w + buffers_extend)
    / nullif(buf_w + buffers_extend + blks_read, 0), 1) AS w_pct_ext,
  round(disk.r_mb / 1000) AS disk_r_gb,
  round(disk.w_mb / 1000) AS disk_w_gb,
  round(t.wal_written / 1e9) AS wal_gb,
  CASE WHEN disk.r_mb + disk.w_mb >= :min_mb THEN
    round(100.0 * disk.w_mb / nullif(disk.r_mb + disk.w_mb, 0), 1) END AS w_pct_disk,
  CASE WHEN disk.r_mb + disk.w_mb >= :min_mb THEN
    round(100.0 * greatest(disk.w_mb - t.wal_written / 1e6, 0)
      / nullif(disk.r_mb + greatest(disk.w_mb - t.wal_written / 1e6, 0), 0), 1) END AS w_pct_data
FROM t
LEFT JOIN disk USING (server, test)
ORDER BY t.test;
