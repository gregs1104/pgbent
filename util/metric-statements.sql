-- pg_stat_statements rows that changed in the last 10 seconds, summed per
-- queryid, cumulative since benchwarmer's pg_stat_statements_reset().
-- benchwarmer imports psql-statements.log into test_statements_data; query
-- text is in the end-of-test test_statements snapshot. Entries only update
-- when a statement ends, so one long statement is one row at its finish.
-- Queries marked "-collector */" (pgbent's own collectors) are left out.
\set QUIET on
CREATE TEMP TABLE /* pgbent-collector */ pgbent_stmt_prev (queryid bigint, calls bigint, total_exec_time double precision);
\set QUIET off

WITH cur AS (
  SELECT /* pgbent-collector */ queryid,
    sum(calls)::bigint AS calls, sum(total_exec_time) AS total_exec_time, sum(rows)::bigint AS rows,
    sum(shared_blks_hit)::bigint AS shared_blks_hit, sum(shared_blks_read)::bigint AS shared_blks_read,
    sum(shared_blks_dirtied)::bigint AS shared_blks_dirtied, sum(shared_blks_written)::bigint AS shared_blks_written,
    sum(local_blks_read + local_blks_written)::bigint AS local_blks_io,
    sum(temp_blks_read)::bigint AS temp_blks_read, sum(temp_blks_written)::bigint AS temp_blks_written,
    sum(shared_blk_read_time) AS blk_read_time, sum(shared_blk_write_time) AS blk_write_time,
    sum(temp_blk_read_time + temp_blk_write_time) AS temp_blk_time,
    sum(wal_records)::bigint AS wal_records, sum(wal_fpi)::bigint AS wal_fpi, sum(wal_bytes) AS wal_bytes,
    sum(parallel_workers_launched)::bigint AS parallel_workers_launched
  FROM pg_stat_statements
  WHERE queryid IS NOT NULL AND query NOT LIKE '%-collector */%'
  GROUP BY queryid),
changed AS (
  SELECT c.* FROM cur c LEFT JOIN pgbent_stmt_prev p USING (queryid)
  WHERE p.queryid IS NULL OR p.calls <> c.calls OR p.total_exec_time <> c.total_exec_time),
del AS (DELETE FROM pgbent_stmt_prev),
ins AS (INSERT INTO pgbent_stmt_prev SELECT queryid, calls, total_exec_time FROM cur)
SELECT ' ', queryid, calls, round(total_exec_time::numeric, 3), rows,
  shared_blks_hit, shared_blks_read, shared_blks_dirtied, shared_blks_written, local_blks_io,
  temp_blks_read, temp_blks_written,
  round(blk_read_time::numeric, 3), round(blk_write_time::numeric, 3), round(temp_blk_time::numeric, 3),
  wal_records, wal_fpi, wal_bytes, parallel_workers_launched
FROM changed;

\watch 10
