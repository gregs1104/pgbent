-- PG17 tier of metric-query.sql (see that file). pg_stat_checkpointer is
-- new and buffers_backend is gone, so backend writes come from pg_stat_io;
-- WAL write/sync counts are still in pg_stat_wal.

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
    coalesce(sum(writes) FILTER (WHERE backend_type NOT IN ('checkpointer','background writer')), 0) AS backend,
    coalesce(sum(reads), 0) AS reads,
    coalesce(sum(extends), 0) AS extends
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
    (w.wal_buffers_full, 'pg_wal_buffers_full'),
    (w.wal_write, 'pg_wal_writes'),
    (w.wal_sync, 'pg_wal_syncs')) v(value, metric);

\watch 1
