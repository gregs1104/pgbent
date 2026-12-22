-- How much measured disk I/O Postgres's own counters account for, per test.
--
-- Writes: shared buffer writes (test_stat_io non-WAL write_bytes when
-- collected, else test_bgwriter checkpoint + bgwriter + backend) + WAL
-- written (PG18+ test_stat_io WAL write_bytes when collected, else
-- tests.wal_written) + temp file bytes + bulk writes, vs iostat write MB/s
-- summed over the test's database devices (tests.db_disks).
--
-- Temp bytes are the larger of pg_stat_database.temp_bytes and the summed
-- pg_stat_statements temp_blks_written for the test. temp_bytes counts each
-- temp file once, but a parallel tuplesort (CREATE INDEX) writes every tape
-- block twice (write, read back, rewrite for the merge), which only the
-- statement block counters see: parallel CREATE INDEX = 2.00x temp_bytes,
-- serial CLUSTER heap sort = 1x. Runs without one-shot statements saved
-- (before benchwarmer used calls>=1) fall back to temp_bytes. The page cache
-- can absorb short-lived temp I/O, so a ratio below 100% on spilling queries
-- (ClickBench) is that absorption, not missing accounting; sustained spills
-- far larger than RAM (CBC CREATE INDEX / CLUSTER) reconcile to ~100%. These
-- are best-case estimates, and tmp_absorbed_pct is only a rough one: large sort
-- files always end up on disk, so even a spill the cache held at first is
-- mostly written by the time the test ends.
--
-- Bulk writes are what the smgr bulk-write path puts on disk without any
-- pg_stat_io write: for the CBC steps only, CLUSTER's rewritten relation
-- (database size at the end of the step) and CREATE INDEX's new index
-- (database size growth over the previous test in the set). buffers_extend is reported beside
-- it but not added: buffered extends are written again on eviction and show up
-- in the buffer writes. Uncounted write paths: smgr bulk writes (CREATE INDEX,
-- CLUSTER new heap/index) and multi-pass tuplesort tape rewrites (logtape.c
-- block reuse inside BufFile is not added to pg_stat_database.temp_bytes).
--
-- Reads: relation reads (test_stat_io read_bytes or blks_read) vs iostat read
-- MB/s, plus read_tmp_pct adding temp_bytes as a lower bound on uncounted
-- BufFileRead traffic during external sorts (CREATE INDEX, CLUSTER). Ratios
-- above 100% mean the OS page cache served part of the scan.
--
-- Linux only: Darwin diskN_MB/s is read+write combined. PG17+ rows whose
-- buffers_backend held buffers_alloc (buffers_alloc = 0) count no backend
-- writes when test_stat_io is absent, same rule as reports/rw-ratio.sql. Disk
-- averages come from the submission table, so rebuild/insert into it after
-- loading new tests.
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
  io.has_io IS NOT NULL AS has_stat_io,
  coalesce(io.rel_write_bytes,
    (b.buffers_checkpoint + b.buffers_clean
      + CASE WHEN substring(t.server_version FROM 'PostgreSQL ([0-9]+)')::int >= 17
              AND b.buffers_alloc = 0 THEN 0
             ELSE coalesce(b.buffers_backend, 0) END)::numeric * 8192) AS buf_w_bytes,
  coalesce(io.extend_bytes, coalesce(b.buffers_extend, 0)::numeric * 8192) AS ext_bytes,
  coalesce(io.wal_write_bytes, coalesce(t.wal_written, 0)::numeric) AS wal_bytes,
  coalesce(t.wal_written, 0)::numeric AS wal_lsn_bytes,
  io.wal_write_bytes AS io_wal_bytes,
  greatest(coalesce(d.temp_bytes, 0), coalesce(st.tmp_w_bytes, 0))::numeric AS temp_bytes,
  greatest(coalesce(d.temp_bytes, 0), coalesce(st.tmp_r_bytes, 0))::numeric AS temp_r_bytes,
  coalesce(bk.bulk_bytes, 0)::numeric AS bulk_bytes,
  coalesce(io.read_bytes, d.blks_read::numeric * 8192) AS read_bytes,
  s.avg_write_mbps::numeric AS disk_w,
  s.avg_read_mbps::numeric AS disk_r
FROM submission s
JOIN tests t ON t.server = s.server AND t.test = s.test
JOIN test_bgwriter b ON b.server = s.server AND b.test = s.test
JOIN test_stat_database d ON d.server = s.server AND d.test = s.test
LEFT JOIN (
  SELECT server, test,
    sum(temp_blks_written)::numeric * 8192 AS tmp_w_bytes,
    sum(temp_blks_read)::numeric * 8192 AS tmp_r_bytes
  FROM test_statements GROUP BY server, test
) st ON st.server = s.server AND st.test = s.test
LEFT JOIN (
  SELECT server, test,
    CASE WHEN script ~ '-cluster$' THEN dbsize
         WHEN script ~ '-index$' THEN greatest(dbsize - prev_db, 0) END AS bulk_bytes
  FROM (
    SELECT server, test, script, dbsize,
      lag(dbsize) OVER (PARTITION BY server, set ORDER BY test) AS prev_db
    FROM tests
  ) x
) bk ON bk.server = s.server AND bk.test = s.test
LEFT JOIN (
  SELECT server, test, 1 AS has_io,
    sum(write_bytes) FILTER (WHERE object <> 'wal')::numeric AS rel_write_bytes,
    sum(write_bytes) FILTER (WHERE object = 'wal')::numeric AS wal_write_bytes,
    sum(extend_bytes) FILTER (WHERE object <> 'wal')::numeric AS extend_bytes,
    sum(read_bytes) FILTER (WHERE object <> 'wal')::numeric AS read_bytes
  FROM test_stat_io
  GROUP BY server, test
) io ON io.server = s.server AND io.test = s.test
WHERE s.server NOT IN ('abbey', 'decade', 'friday')
  AND s.avg_write_mbps IS NOT NULL
  AND t.end_time > t.start_time;

ALTER TABLE io_acct
  ADD COLUMN buf_w numeric, ADD COLUMN ext numeric, ADD COLUMN wal numeric,
  ADD COLUMN tmp numeric, ADD COLUMN tmp_r numeric, ADD COLUMN bulk numeric,
  ADD COLUMN pg_w numeric, ADD COLUMN pg_r numeric;
UPDATE io_acct SET
  buf_w = buf_w_bytes / secs / 1048576,
  ext   = ext_bytes   / secs / 1048576,
  wal   = wal_bytes   / secs / 1048576,
  tmp   = temp_bytes  / secs / 1048576,
  tmp_r = temp_r_bytes / secs / 1048576,
  bulk  = bulk_bytes  / secs / 1048576,
  pg_r  = read_bytes  / secs / 1048576;
UPDATE io_acct SET pg_w = buf_w + wal + tmp + bulk;

\echo
\echo Writes by workload family (tests with disk write >= :min_mbps MB/s)
\echo pct columns: share of measured disk write MB/s; acct = buffers+WAL+temp+bulk
SELECT family, count(*) AS tests,
  round(avg(disk_w)) AS disk_w,
  round(100 * sum(buf_w) / sum(disk_w)) AS buf_pct,
  round(100 * sum(wal) / sum(disk_w)) AS wal_pct,
  round(100 * sum(tmp) / sum(disk_w)) AS tmp_pct,
  round(100 * sum(bulk) / sum(disk_w)) AS bulk_pct,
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
\echo read_pct: relation read MB/s / disk read MB/s; read_tmp_pct adds temp reads
SELECT family, count(*) AS tests,
  round(avg(disk_r)) AS disk_r,
  round(100 * sum(pg_r) / sum(disk_r)) AS read_pct,
  round(100 * sum(pg_r + tmp_r) / sum(disk_r)) AS read_tmp_pct,
  round(100 * percentile_cont(0.5) WITHIN GROUP (ORDER BY pg_r / disk_r)) AS med_pct
FROM io_acct
WHERE disk_r >= :min_mbps
GROUP BY 1 ORDER BY sum(disk_r * secs) DESC;

\echo
\echo Per-test accounting where test_stat_io is collected (MB/s and % of disk)
SELECT server, set, test, ver, script, round(secs) AS secs,
  round(disk_w) AS disk_w, round(buf_w) AS rel_w, round(wal) AS wal_w,
  round(wal_lsn_bytes / secs / 1048576) AS wal_lsn,
  round(tmp) AS tmp_w, round(bulk) AS bulk_w,
  CASE WHEN disk_w >= 1 THEN round(100 * pg_w / disk_w) END AS acct_w_pct,
  -- Share of the temp writes the page cache absorbed, when counters add up to
  -- more than the disk wrote: (counted - disk) / temp. A lower bound; blank when
  -- nothing spilled or the disk wrote at least what was counted. Very rough:
  -- large sort files always reach disk eventually.
  CASE WHEN tmp >= 1 AND pg_w > disk_w THEN round(100 * least(1, (pg_w - disk_w) / tmp)) END AS tmp_absorbed_pct,
  round(disk_r) AS disk_r, round(pg_r) AS rel_r,
  CASE WHEN disk_r >= 1 THEN round(100 * (pg_r + tmp_r) / disk_r) END AS acct_r_pct
FROM io_acct
WHERE has_stat_io
ORDER BY server, test;
