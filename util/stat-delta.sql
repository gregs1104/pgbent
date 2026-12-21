-- Store end-of-test test_stat_io / test_stat_wal as end minus start snapshot.
-- Run by benchwarmer from the test result directory after it writes
-- stat_io_{start,end}.csv (PG16+) and stat_wal_{start,end}.csv.
-- stats_reset is the end snapshot's, so a reset that took effect shows up
-- as a timestamp at test start.

CREATE TEMP TABLE io_start (LIKE test_stat_io);
CREATE TEMP TABLE io_end (LIKE test_stat_io);
CREATE TEMP TABLE wal_start (LIKE test_stat_wal);
CREATE TEMP TABLE wal_end (LIKE test_stat_wal);

\set have_io `test -s stat_io_start.csv && test -s stat_io_end.csv && echo 1 || echo 0`
\if :have_io
\copy io_start FROM 'stat_io_start.csv' WITH CSV HEADER
\copy io_end FROM 'stat_io_end.csv' WITH CSV HEADER

-- Rows with no activity during the test are dropped.
INSERT INTO test_stat_io
SELECT * FROM (
  SELECT e.server, e.test, e.collected, e.stats_reset,
    e.backend_type, e.object, e.context,
    e.reads - coalesce(s.reads, 0) AS reads,
    e.read_bytes - coalesce(s.read_bytes, 0) AS read_bytes,
    e.read_time - coalesce(s.read_time, 0) AS read_time,
    e.writes - coalesce(s.writes, 0) AS writes,
    e.write_bytes - coalesce(s.write_bytes, 0) AS write_bytes,
    e.write_time - coalesce(s.write_time, 0) AS write_time,
    e.writebacks - coalesce(s.writebacks, 0) AS writebacks,
    e.writeback_time - coalesce(s.writeback_time, 0) AS writeback_time,
    e.extends - coalesce(s.extends, 0) AS extends,
    e.extend_bytes - coalesce(s.extend_bytes, 0) AS extend_bytes,
    e.extend_time - coalesce(s.extend_time, 0) AS extend_time,
    e.hits - coalesce(s.hits, 0) AS hits,
    e.evictions - coalesce(s.evictions, 0) AS evictions,
    e.reuses - coalesce(s.reuses, 0) AS reuses,
    e.fsyncs - coalesce(s.fsyncs, 0) AS fsyncs,
    e.fsync_time - coalesce(s.fsync_time, 0) AS fsync_time
  FROM io_end e LEFT JOIN io_start s
    USING (backend_type, object, context)
  ) d
WHERE coalesce(reads,0) + coalesce(writes,0) + coalesce(extends,0) + coalesce(hits,0) +
  coalesce(evictions,0) + coalesce(reuses,0) + coalesce(fsyncs,0) + coalesce(writebacks,0) > 0;
\endif

\set have_wal `test -s stat_wal_start.csv && test -s stat_wal_end.csv && echo 1 || echo 0`
\if :have_wal
\copy wal_start FROM 'stat_wal_start.csv' WITH CSV HEADER
\copy wal_end FROM 'stat_wal_end.csv' WITH CSV HEADER

INSERT INTO test_stat_wal
SELECT e.server, e.test, e.collected, e.stats_reset,
  e.wal_records - s.wal_records, e.wal_fpi - s.wal_fpi,
  e.wal_bytes - s.wal_bytes, e.wal_buffers_full - s.wal_buffers_full,
  e.wal_write - s.wal_write, e.wal_sync - s.wal_sync,
  e.wal_write_time - s.wal_write_time, e.wal_sync_time - s.wal_sync_time
FROM wal_end e, wal_start s;
\endif
