-- Save custom metrics that import into pgbench-tools test_metrics table.
-- Runs with timed-os-stats as long as first field starts with "|" delimiter.
--
-- PG18+ tier. benchwarmer picks metric-query-15/16/17.sql for older servers;
-- a column or view missing on the server fails the whole \watch, so each
-- version keeps its own file. pg_* counters (style 'counter' in
-- metrics_info) are cumulative since benchwarmer's start-of-test reset;
-- viewers take per-second deltas. pg_buffercache rows come from
-- metric-buffercache.sql on a separate 10 second loop.

SELECT
  ' ',
  count(*) AS tot,
  'pg_clients_' || coalesce(state,'inactive') AS metric
  FROM pg_stat_activity
    WHERE backend_type='client backend'
    GROUP BY state
UNION ALL
SELECT
  ' ',
  ROUND((EXTRACT(EPOCH FROM max(current_timestamp - backend_start)))) AS query_runtime_sec,
  'pg_max_query_runtime_sec' AS metric
  FROM pg_stat_activity
    WHERE backend_type='client backend'
UNION ALL
SELECT
  ' ',
  pg_database_size(current_database()),
  'pg_db_size'
UNION ALL
-- Active client backends by wait event; pg_wait_CPU is running, not waiting.
SELECT
  ' ',
  count(*),
  'pg_wait_' || coalesce(wait_event_type || ':' || wait_event, 'CPU')
  FROM pg_stat_activity
    WHERE backend_type='client backend' AND state='active' AND pid <> pg_backend_pid()
    GROUP BY 3
UNION ALL
SELECT ' ', buffers_written, 'pg_ckpt_buffers_written' FROM pg_stat_checkpointer
UNION ALL
SELECT ' ', buffers_clean, 'pg_bgw_buffers_clean' FROM pg_stat_bgwriter
UNION ALL
SELECT ' ', v.value, v.metric FROM
  (SELECT
    (coalesce(sum(write_bytes) FILTER (WHERE backend_type NOT IN ('checkpointer','background writer')), 0) / 8192)::bigint AS backend,
    (coalesce(sum(read_bytes), 0) / 8192)::bigint AS reads,
    (coalesce(sum(extend_bytes), 0) / 8192)::bigint AS extends
    FROM pg_stat_io WHERE object='relation') r,
  LATERAL (VALUES
    (r.backend, 'pg_backend_buffers_written'),
    (r.reads, 'pg_relation_reads'),
    (r.extends, 'pg_relation_extends')) v(value, metric)
UNION ALL
SELECT ' ', v.value, v.metric FROM pg_stat_wal w,
  LATERAL (VALUES
    (w.wal_records::numeric, 'pg_wal_records'),
    (w.wal_fpi, 'pg_wal_fpi'),
    (w.wal_bytes, 'pg_wal_bytes'),
    (w.wal_buffers_full, 'pg_wal_buffers_full')) v(value, metric)
UNION ALL
-- WAL written to disk, including partial pages rewritten by later flushes;
-- pg_wal_written_bytes over pg_wal_bytes is the rewrite overhead.
SELECT ' ', v.value, v.metric FROM
  (SELECT coalesce(sum(writes), 0) AS writes, coalesce(sum(write_bytes), 0) AS bytes,
     coalesce(sum(fsyncs), 0) AS fsyncs
   FROM pg_stat_io WHERE object='wal' AND context='normal') w,
  LATERAL (VALUES
    (w.writes, 'pg_wal_writes'),
    (w.bytes, 'pg_wal_written_bytes'),
    (w.fsyncs, 'pg_wal_syncs')) v(value, metric);

\watch 1
