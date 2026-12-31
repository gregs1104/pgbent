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
    (w.fsyncs, 'pg_wal_syncs')) v(value, metric)
UNION ALL
-- pg_stat_io split by source in bytes, the groups reports/io-accounting.sql
-- adds up to account for disk I/O. pg_io_write_wal
-- includes WAL segment init writes, unlike pg_wal_written_bytes above.
SELECT ' ', v.value, v.metric FROM
  (SELECT
    sum(write_bytes) FILTER (WHERE object = 'relation' AND backend_type = 'checkpointer') AS w_ckpt,
    sum(write_bytes) FILTER (WHERE object = 'relation' AND backend_type = 'background writer') AS w_bgw,
    sum(write_bytes) FILTER (WHERE object = 'relation' AND backend_type NOT IN ('checkpointer', 'background writer')
      AND context IN ('normal', 'init')) AS w_backend,
    sum(write_bytes) FILTER (WHERE object = 'relation' AND backend_type NOT IN ('checkpointer', 'background writer')
      AND context NOT IN ('normal', 'init')) AS w_ring,
    sum(write_bytes) FILTER (WHERE object = 'temp relation') AS w_temp,
    sum(write_bytes) FILTER (WHERE object = 'wal') AS w_wal,
    sum(extend_bytes) FILTER (WHERE object <> 'wal') AS extend,
    sum(read_bytes) FILTER (WHERE object = 'relation' AND context NOT IN ('bulkread', 'vacuum', 'bulkwrite')) AS r_normal,
    sum(read_bytes) FILTER (WHERE object = 'relation' AND context = 'bulkread') AS r_bulkread,
    sum(read_bytes) FILTER (WHERE object = 'relation' AND context = 'vacuum') AS r_vacuum,
    sum(read_bytes) FILTER (WHERE object = 'relation' AND context = 'bulkwrite') AS r_bulkwrite,
    sum(read_bytes) FILTER (WHERE object = 'temp relation') AS r_temp,
    sum(read_bytes) FILTER (WHERE object = 'wal') AS r_wal
   FROM pg_stat_io) i,
  LATERAL (VALUES
    (coalesce(i.w_ckpt, 0), 'pg_io_write_checkpointer'),
    (coalesce(i.w_bgw, 0), 'pg_io_write_bgwriter'),
    (coalesce(i.w_backend, 0), 'pg_io_write_backend'),
    (coalesce(i.w_ring, 0), 'pg_io_write_ring'),
    (coalesce(i.w_temp, 0), 'pg_io_write_temp_tables'),
    (coalesce(i.w_wal, 0), 'pg_io_write_wal'),
    (coalesce(i.extend, 0), 'pg_io_extend'),
    (coalesce(i.r_normal, 0), 'pg_io_read_normal'),
    (coalesce(i.r_bulkread, 0), 'pg_io_read_bulkread'),
    (coalesce(i.r_vacuum, 0), 'pg_io_read_vacuum'),
    (coalesce(i.r_bulkwrite, 0), 'pg_io_read_bulkwrite'),
    (coalesce(i.r_temp, 0), 'pg_io_read_temp_tables'),
    (coalesce(i.r_wal, 0), 'pg_io_read_wal')) v(value, metric)
UNION ALL
-- Temp file bytes for this database, counted when each file is deleted.
SELECT ' ', temp_bytes, 'pg_temp_bytes' FROM pg_stat_database WHERE datname = current_database()
UNION ALL
-- Busy non-client processes by wait event: parallel and I/O workers,
-- autovacuum, checkpointer, WAL writer. Activity waits are their idle loops.
-- pg_bwait_<backend_type>:CPU is running, not waiting.
SELECT /* pgbent-collector */
  ' ',
  count(*),
  'pg_bwait_' || replace(backend_type, ' ', '_') || ':' || coalesce(wait_event_type || ':' || wait_event, 'CPU')
  FROM pg_stat_activity
    WHERE backend_type <> 'client backend' AND wait_event_type IS DISTINCT FROM 'Activity'
      AND (state IS NULL OR state = 'active') AND pid <> pg_backend_pid()
    GROUP BY 3
UNION ALL
-- Operation counts and times (track_io_timing, track_wal_io_timing) for
-- average latency per I/O; hits, evictions and ring reuses are the clock
-- sweep side of Queue 1.
SELECT ' ', v.value, v.metric FROM
  (SELECT
    sum(reads) FILTER (WHERE object = 'relation') AS reads,
    sum(read_time) FILTER (WHERE object = 'relation') AS read_time,
    sum(writes) FILTER (WHERE object = 'relation') AS writes,
    sum(write_time) FILTER (WHERE object = 'relation') AS write_time,
    sum(writebacks) FILTER (WHERE object = 'relation') AS writebacks,
    sum(extend_time) FILTER (WHERE object = 'relation') AS extend_time,
    sum(fsync_time) FILTER (WHERE object = 'relation') AS fsync_time,
    sum(hits) FILTER (WHERE object = 'relation') AS hits,
    sum(evictions) FILTER (WHERE object = 'relation') AS evictions,
    sum(reuses) FILTER (WHERE object = 'relation') AS reuses,
    sum(reads) FILTER (WHERE object = 'temp relation') AS temp_reads,
    sum(read_time) FILTER (WHERE object = 'temp relation') AS temp_read_time,
    sum(write_time) FILTER (WHERE object = 'wal') AS wal_write_time,
    sum(fsync_time) FILTER (WHERE object = 'wal') AS wal_fsync_time
   FROM pg_stat_io) i,
  LATERAL (VALUES
    (coalesce(i.reads, 0), 'pg_io_reads'),
    (coalesce(i.read_time, 0), 'pg_io_read_time_ms'),
    (coalesce(i.writes, 0), 'pg_io_writes'),
    (coalesce(i.write_time, 0), 'pg_io_write_time_ms'),
    (coalesce(i.writebacks, 0), 'pg_io_writebacks'),
    (coalesce(i.extend_time, 0), 'pg_io_extend_time_ms'),
    (coalesce(i.fsync_time, 0), 'pg_io_fsync_time_ms'),
    (coalesce(i.hits, 0), 'pg_io_hits'),
    (coalesce(i.evictions, 0), 'pg_io_evictions'),
    (coalesce(i.reuses, 0), 'pg_io_reuses'),
    (coalesce(i.temp_reads, 0), 'pg_io_temp_table_reads'),
    (coalesce(i.temp_read_time, 0), 'pg_io_temp_table_read_time_ms'),
    (coalesce(i.wal_write_time, 0), 'pg_wal_write_time_ms'),
    (coalesce(i.wal_fsync_time, 0), 'pg_wal_fsync_time_ms')) v(value, metric)
UNION ALL
-- Checkpoint starts and finishes; buffers_written above only moves at the end.
SELECT ' ', v.value, v.metric FROM pg_stat_checkpointer c,
  LATERAL (VALUES
    (c.num_timed::numeric, 'pg_ckpt_num_timed'),
    (c.num_requested, 'pg_ckpt_num_requested'),
    (c.num_done, 'pg_ckpt_num_done'),
    (c.write_time, 'pg_ckpt_write_time_ms'),
    (c.sync_time, 'pg_ckpt_sync_time_ms')) v(value, metric)
UNION ALL
-- Progress views, the live signal inside one long statement. Phase rows count
-- backends in each phase; done/total rows sum across them.
SELECT ' ', count(*), 'pg_progress_create_index:' || phase FROM pg_stat_progress_create_index GROUP BY phase
UNION ALL
SELECT ' ', v.value, v.metric FROM
  (SELECT sum(blocks_done) AS bd, sum(blocks_total) AS bt, sum(tuples_done) AS td, sum(tuples_total) AS tt
   FROM pg_stat_progress_create_index HAVING count(*) > 0) p,
  LATERAL (VALUES
    (p.bd, 'pg_progress_create_index_blocks_done'), (p.bt, 'pg_progress_create_index_blocks_total'),
    (p.td, 'pg_progress_create_index_tuples_done'), (p.tt, 'pg_progress_create_index_tuples_total')) v(value, metric)
UNION ALL
SELECT ' ', count(*), 'pg_progress_cluster:' || phase FROM pg_stat_progress_cluster GROUP BY phase
UNION ALL
SELECT ' ', v.value, v.metric FROM
  (SELECT sum(heap_blks_scanned) AS bs, sum(heap_blks_total) AS bt,
     sum(heap_tuples_scanned) AS ts, sum(heap_tuples_written) AS tw, sum(index_rebuild_count) AS ir
   FROM pg_stat_progress_cluster HAVING count(*) > 0) p,
  LATERAL (VALUES
    (p.bs, 'pg_progress_cluster_heap_blks_scanned'), (p.bt, 'pg_progress_cluster_heap_blks_total'),
    (p.ts, 'pg_progress_cluster_heap_tuples_scanned'), (p.tw, 'pg_progress_cluster_heap_tuples_written'),
    (p.ir, 'pg_progress_cluster_index_rebuild_count')) v(value, metric)
UNION ALL
SELECT ' ', count(*), 'pg_progress_vacuum:' || phase FROM pg_stat_progress_vacuum GROUP BY phase
UNION ALL
SELECT ' ', v.value, v.metric FROM
  (SELECT sum(heap_blks_scanned) AS bs, sum(heap_blks_vacuumed) AS bv, sum(heap_blks_total) AS bt,
     sum(index_vacuum_count) AS iv, sum(dead_tuple_bytes) AS db
   FROM pg_stat_progress_vacuum HAVING count(*) > 0) p,
  LATERAL (VALUES
    (p.bs, 'pg_progress_vacuum_heap_blks_scanned'), (p.bv, 'pg_progress_vacuum_heap_blks_vacuumed'),
    (p.bt, 'pg_progress_vacuum_heap_blks_total'), (p.iv, 'pg_progress_vacuum_index_vacuum_count'),
    (p.db, 'pg_progress_vacuum_dead_tuple_bytes')) v(value, metric)
UNION ALL
SELECT ' ', count(*), 'pg_progress_analyze:' || phase FROM pg_stat_progress_analyze GROUP BY phase
UNION ALL
SELECT ' ', v.value, v.metric FROM
  (SELECT sum(sample_blks_scanned) AS bs, sum(sample_blks_total) AS bt
   FROM pg_stat_progress_analyze HAVING count(*) > 0) p,
  LATERAL (VALUES
    (p.bs, 'pg_progress_analyze_sample_blks_scanned'), (p.bt, 'pg_progress_analyze_sample_blks_total')) v(value, metric)
UNION ALL
SELECT ' ', count(*), 'pg_progress_copy:' || command FROM pg_stat_progress_copy GROUP BY command
UNION ALL
SELECT ' ', v.value, v.metric FROM
  (SELECT sum(bytes_processed) AS bp, sum(bytes_total) AS bt, sum(tuples_processed) AS tp
   FROM pg_stat_progress_copy HAVING count(*) > 0) p,
  LATERAL (VALUES
    (p.bp, 'pg_progress_copy_bytes_processed'), (p.bt, 'pg_progress_copy_bytes_total'),
    (p.tp, 'pg_progress_copy_tuples_processed')) v(value, metric)
UNION ALL
-- pg_aios is a live snapshot of in-use AIO handles, not a counter.
-- Totals always emit so idle seconds stay on the trace.
SELECT /* pgbent-collector */ ' ', v.value, v.metric FROM
  (SELECT count(*)::numeric AS handles, coalesce(sum(length), 0) AS bytes
   FROM pg_aios) a,
  LATERAL (VALUES
    (a.handles, 'pg_aios_handles'),
    (a.bytes, 'pg_aios_bytes')) v(value, metric)
UNION ALL
-- Histogram of handle count by state and length. Empty seconds emit
-- no histogram rows; pg_aios_handles stays 0.
SELECT /* pgbent-collector */
  ' ',
  count(*),
  'pg_aios_' || state || ':' || coalesce(length, 0)
  FROM pg_aios
  GROUP BY 3;

\watch 1
