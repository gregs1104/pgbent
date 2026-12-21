-- How much measured disk I/O Postgres's own counters account for, per test.
--
-- Writes: shared buffer writes (checkpoint + bgwriter + backend) + WAL
-- written + temp file bytes, vs iostat write MB/s summed over the test's
-- database devices (tests.db_disks). buffers_extend is reported beside it
-- but not added: buffered extends are written again on eviction and show
-- up in the buffer writes. Bulk writes that skip shared buffers (CREATE
-- INDEX, CLUSTER, COPY FREEZE/CTAS ring writes before PG16 pg_stat_io)
-- are not in any counter, so the gap there is the point of the report.
--
-- Reads: blks_read (Postgres reads from the OS, page cache or disk) vs
-- iostat read MB/s. A ratio above 100% means the page cache served it.
--
-- Linux only: Darwin diskN_MB/s is read+write combined. PG17+ rows whose
-- buffers_backend held buffers_alloc (buffers_alloc = 0) count no backend
-- writes, same rule as reports/rw-ratio.sql. Disk averages come from the
-- submission table, so rebuild it after loading new tests.
--
--   psql -d results -f reports/io-accounting.sql
--   psql -d results -v min_mbps=50 -f reports/io-accounting.sql

\pset null ''
\if :{?min_mbps}
\else
  \set min_mbps 20
\endif

DROP TABLE IF EXISTS io_acct;
CREATE TEMP TABLE io_acct AS
SELECT
  s.server, t.set, s.test, s.script,
  CASE
    WHEN s.script LIKE 'cbc/%' THEN regexp_replace(s.script, '^cbc/cbc-t[0-9]+-', 'cbc ')
    WHEN s.script LIKE 'osm2pgsql%' THEN 'osm2pgsql'
    WHEN s.script ~ '^(cb-[0-9]+|clickbench)$' THEN 'clickbench query'
    WHEN s.script LIKE 'clickbench-load%' THEN 'clickbench load'
    WHEN s.script LIKE ':-i%' THEN 'pgbench init'
    WHEN s.script LIKE 'ctastorm%' THEN 'ctastorm'
    WHEN s.script IN ('nobranch', 'tpc-b', 'insert', 'update') THEN 'pgbench write'
    WHEN s.script LIKE 'select%' OR s.script = 'nothing' THEN 'pgbench select'
    ELSE s.script END AS family,
  substring(t.server_version FROM 'PostgreSQL ([0-9]+)')::int AS ver,
  extract(epoch FROM t.end_time - t.start_time)::numeric AS secs,
  (b.buffers_checkpoint + b.buffers_clean
    + CASE WHEN substring(t.server_version FROM 'PostgreSQL ([0-9]+)')::int >= 17
            AND b.buffers_alloc = 0 THEN 0
           ELSE coalesce(b.buffers_backend, 0) END)::numeric * 8192 AS buf_w_bytes,
  coalesce(b.buffers_extend, 0)::numeric * 8192 AS ext_bytes,
  coalesce(t.wal_written, 0)::numeric AS wal_bytes,
  coalesce(d.temp_bytes, 0)::numeric AS temp_bytes,
  d.blks_read::numeric * 8192 AS read_bytes,
  s.avg_write_mbps::numeric AS disk_w,
  s.avg_read_mbps::numeric AS disk_r
FROM submission s
JOIN tests t ON t.server = s.server AND t.test = s.test
JOIN test_bgwriter b ON b.server = s.server AND b.test = s.test
JOIN test_stat_database d ON d.server = s.server AND d.test = s.test
WHERE s.server NOT IN ('abbey', 'decade', 'friday')
  AND s.avg_write_mbps IS NOT NULL
  AND t.end_time > t.start_time;

ALTER TABLE io_acct
  ADD COLUMN buf_w numeric, ADD COLUMN ext numeric, ADD COLUMN wal numeric,
  ADD COLUMN tmp numeric, ADD COLUMN pg_w numeric, ADD COLUMN pg_r numeric;
UPDATE io_acct SET
  buf_w = buf_w_bytes / secs / 1048576,
  ext   = ext_bytes   / secs / 1048576,
  wal   = wal_bytes   / secs / 1048576,
  tmp   = temp_bytes  / secs / 1048576,
  pg_r  = read_bytes  / secs / 1048576;
UPDATE io_acct SET pg_w = buf_w + wal + tmp;

\echo
\echo Writes by workload family (tests with disk write >= :min_mbps MB/s)
\echo pct columns: share of measured disk write MB/s; acct = buffers+WAL+temp
SELECT family, count(*) AS tests,
  round(avg(disk_w)) AS disk_w,
  round(100 * sum(buf_w) / sum(disk_w)) AS buf_pct,
  round(100 * sum(wal) / sum(disk_w)) AS wal_pct,
  round(100 * sum(tmp) / sum(disk_w)) AS tmp_pct,
  round(100 * sum(pg_w) / sum(disk_w)) AS acct_pct,
  round(100 * sum(ext) / sum(disk_w)) AS ext_pct,
  round(100 * percentile_cont(0.5) WITHIN GROUP (ORDER BY pg_w / disk_w)) AS med_pct,
  round(100 * percentile_cont(0.1) WITHIN GROUP (ORDER BY pg_w / disk_w)) AS p10_pct,
  round(100 * percentile_cont(0.9) WITHIN GROUP (ORDER BY pg_w / disk_w)) AS p90_pct
FROM io_acct
WHERE disk_w >= :min_mbps
GROUP BY 1 ORDER BY sum(disk_w * secs) DESC;

\echo
\echo Writes by server (same filter)
SELECT server, count(*) AS tests,
  round(100 * sum(pg_w) / sum(disk_w)) AS acct_pct,
  round(100 * percentile_cont(0.5) WITHIN GROUP (ORDER BY pg_w / disk_w)) AS med_pct,
  round(corr(pg_w, disk_w)::numeric, 3) AS r
FROM io_acct WHERE disk_w >= :min_mbps
GROUP BY 1 ORDER BY 1;

\echo
\echo Correlation across all tests (Pearson r on MB/s; log r on log10 MB/s)
SELECT count(*) AS tests,
  round(corr(pg_w, disk_w)::numeric, 3) AS r_write,
  round(corr(log(greatest(pg_w, 0.01)), log(disk_w))::numeric, 3) AS log_r_write,
  round(regr_slope(disk_w, pg_w)::numeric, 2) AS disk_per_acct_mb,
  round(corr(pg_r, disk_r)::numeric, 3) AS r_read
FROM io_acct WHERE disk_w >= :min_mbps;

\echo
\echo Reads by workload family (tests with disk read >= :min_mbps MB/s)
\echo read_pct: Postgres blks_read MB/s as a share of disk read MB/s
SELECT family, count(*) AS tests,
  round(avg(disk_r)) AS disk_r,
  round(100 * sum(pg_r) / sum(disk_r)) AS read_pct,
  round(100 * percentile_cont(0.5) WITHIN GROUP (ORDER BY pg_r / disk_r)) AS med_pct
FROM io_acct
WHERE disk_r >= :min_mbps
GROUP BY 1 ORDER BY sum(disk_r * secs) DESC;
