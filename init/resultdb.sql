BEGIN;

DROP TABLE IF EXISTS testset CASCADE;
CREATE TABLE testset(
  server text NOT NULL,
  set serial NOT NULL,
  info text,
  category text
  );

DROP TABLE IF EXISTS tests CASCADE;
CREATE TABLE tests(
  server text NOT NULL,
  test serial,
  set int NOT NULL,
  scale int,
  dbsize int8,
  start_time timestamp default now(),
  end_time timestamp default null,
  tps decimal default 0,
  script text,
  clients int,
  workers int,
  trans int,
  avg_latency float,
  max_latency float,
  percentile_90_latency float,
  wal_written numeric,
  cleanup interval default null,
  rate_limit numeric default null,
  start_latency timestamp default null,
  end_latency timestamp default null,
  trans_latency int default null,
  server_version text default version(),
  client_limit numeric default null,
  multi numeric default 0,
  artifacts jsonb,
  server_mem_gb int,
  server_cpu text,
  server_os_release text,
  conn_method text,
  uname text,
  server_disk text,
  client_info text,
  category text,
  -- Space-separated iostat device names holding the database (data dir,
  -- pg_wal, tablespaces). Disk MB/s reports sum only these; NULL = unknown.
  db_disks text
  );

DROP TABLE IF EXISTS timing;
-- Staging table, for loading in data from CSV
CREATE TABLE timing(
  ts timestamp,
  filenum int,
  latency double precision,
  test int NOT NULL,
  server text,
  schedule_lag double precision
  );

CREATE INDEX idx_timing_test on timing(test,ts);
CREATE INDEX idx_test_latency ON timing (test,latency);

DROP TABLE IF EXISTS test_bgwriter;
CREATE TABLE test_bgwriter(
  test int NOT NULL,
  checkpoints_timed bigint,
  checkpoints_req bigint,
  buffers_checkpoint bigint,
  buffers_clean bigint,
  maxwritten_clean bigint,
  buffers_backend bigint,
  buffers_alloc bigint,
  buffers_backend_fsync bigint,
  max_dirty bigint,
  server text NOT NULL,
  -- pg_stat_io relation extends (PG16+); NULL before 16. Shared-buffer extends
  -- only (CTAS/COPY); CREATE INDEX / CLUSTER bulk writes are not counted
  buffers_extend bigint
);

DROP TABLE IF EXISTS test_stat_database;
CREATE TABLE test_stat_database(
  test int NOT NULL,
  collected timestamp,
  last_reset timestamp,
  numbackends int,
  xact_commit bigint, xact_rollback bigint,
  blks_read bigint, blks_hit bigint,
  tup_returned bigint, tup_fetched bigint, tup_inserted bigint,
  tup_updated bigint, tup_deleted bigint,
  conflicts bigint,
  temp_files bigint, temp_bytes bigint,
  deadlocks bigint,
  blk_read_time double precision, blk_write_time double precision,
  server text NOT NULL
  );

DROP TABLE IF EXISTS test_statio;
CREATE TABLE test_statio(
  test int NOT NULL,
  collected timestamp,
  nspname name,
  tablename name,
  indexname name,
  size bigint,
  rel_blks_read bigint,
  rel_blks_hit bigint,
  server text NOT NULL
);

-- Tables, indexes, and TOAST during the test (util/metric-relations.sql):
-- every 10 s, the tracked relations whose counters moved, cumulative since
-- the start-of-test reset, in blocks. relid 0 / relkind 'd' rows are the
-- database total from pg_stat_database. size_bytes is NULL between the
-- once-a-minute measurements; est_blocks is pg_class.relpages.
DROP TABLE IF EXISTS test_statio_data;
CREATE TABLE test_statio_data(
  server text NOT NULL,
  test int NOT NULL,
  collected timestamp NOT NULL,
  relid bigint NOT NULL,
  nspname text, relname text, relkind text, tablename text,
  scans bigint, blks_hit bigint, blks_read bigint,
  est_blocks bigint, size_bytes bigint
);
CREATE INDEX idx_test_statio_data_test ON test_statio_data(server, test);

DROP TABLE IF EXISTS tmp_statio_import;
CREATE TABLE tmp_statio_import(
  collected timestamp, relid bigint,
  nspname text, relname text, relkind text, tablename text,
  scans bigint, blks_hit bigint, blks_read bigint,
  est_blocks bigint, size_bytes bigint
);

-- pg_stat_io (PG16+) and pg_stat_wal over the test: end minus start
-- snapshot (util/stat-delta.sql). Byte columns are ops * op_bytes before
-- PG18. pg_stat_io keeps only rows with activity.
DROP TABLE IF EXISTS test_stat_io;
CREATE TABLE test_stat_io(
  server text NOT NULL,
  test int NOT NULL,
  collected timestamp,
  stats_reset timestamp,
  backend_type text,
  object text,
  context text,
  reads bigint, read_bytes numeric, read_time double precision,
  writes bigint, write_bytes numeric, write_time double precision,
  writebacks bigint, writeback_time double precision,
  extends bigint, extend_bytes numeric, extend_time double precision,
  hits bigint, evictions bigint, reuses bigint,
  fsyncs bigint, fsync_time double precision
);

-- wal_write / wal_sync and their times left pg_stat_wal in PG18 (NULL there;
-- the counts are in test_stat_io object='wal').
DROP TABLE IF EXISTS test_stat_wal;
CREATE TABLE test_stat_wal(
  server text NOT NULL,
  test int NOT NULL,
  collected timestamp,
  stats_reset timestamp,
  wal_records bigint,
  wal_fpi bigint,
  wal_bytes numeric,
  wal_buffers_full bigint,
  wal_write bigint,
  wal_sync bigint,
  wal_write_time double precision,
  wal_sync_time double precision
);

-- pg_stat_statements during the test (PG18+, util/metric-statements.sql):
-- every 10 s, the queryids whose counters moved, summed over users and
-- nesting, cumulative since the start-of-test reset. Query text is in
-- test_statements.
DROP TABLE IF EXISTS test_statements_data;
CREATE TABLE test_statements_data(
  server text NOT NULL,
  test int NOT NULL,
  collected timestamp NOT NULL,
  queryid bigint NOT NULL,
  calls bigint, total_exec_time double precision, rows bigint,
  shared_blks_hit bigint, shared_blks_read bigint,
  shared_blks_dirtied bigint, shared_blks_written bigint,
  local_blks_io bigint,
  temp_blks_read bigint, temp_blks_written bigint,
  blk_read_time double precision, blk_write_time double precision,
  temp_blk_time double precision,
  wal_records bigint, wal_fpi bigint, wal_bytes numeric,
  parallel_workers_launched bigint
);
CREATE INDEX idx_test_statements_data_test ON test_statements_data(server, test);

DROP TABLE IF EXISTS tmp_statements_import;
CREATE TABLE tmp_statements_import(
  collected timestamp, queryid bigint,
  calls bigint, total_exec_time double precision, rows bigint,
  shared_blks_hit bigint, shared_blks_read bigint,
  shared_blks_dirtied bigint, shared_blks_written bigint,
  local_blks_io bigint,
  temp_blks_read bigint, temp_blks_written bigint,
  blk_read_time double precision, blk_write_time double precision,
  temp_blk_time double precision,
  wal_records bigint, wal_fpi bigint, wal_bytes numeric,
  parallel_workers_launched bigint
);

-- Server log events during the test (util/metric-log.sql tails jsonlog over
-- SQL). event is the jsonlog object; the other columns are pulled out of it
-- for filtering and joining to test_statements_data on query_id = queryid.
-- kind and duration_ms parse message text, which assumes lc_messages = 'C'.
-- Temp file events are logged when the file is deleted, so they mark the end
-- of the statement that wrote them; a parallel sort's files are all logged by
-- the leader.
DROP TABLE IF EXISTS test_log_data;
CREATE TABLE test_log_data(
  server text NOT NULL,
  test int NOT NULL,
  collected timestamp NOT NULL,
  logged timestamptz NOT NULL,
  pid int,
  severity text,
  state_code text,
  query_id bigint,
  backend_type text,
  kind text,
  duration_ms double precision,
  event jsonb NOT NULL
);
CREATE INDEX idx_test_log_data_test ON test_log_data(server, test);

DROP TABLE IF EXISTS tmp_log_import;
CREATE TABLE tmp_log_import(collected timestamp, event jsonb);

DROP TABLE IF EXISTS buckets;
CREATE TABLE buckets (
    bucket_left numeric,
    bucket_right numeric,
    offset_left numeric,
    offset_right numeric,
    latency_left numeric,
    latency_right numeric
);

DROP TABLE IF EXISTS server;
CREATE TABLE server(
    server text NOT NULL PRIMARY KEY,
    server_info text,
    server_cpu text,
    server_mem text,
    server_disk text,
    server_num_proc int,
    server_mem_gb int,
    server_disk_gb int,
    server_details jsonb,
    server_os_release text
  );

DROP TABLE IF EXISTS tmp_metric_import;
CREATE TABLE tmp_metric_import (
    collected timestamp,
    value float,
    metric text NOT NULL
);

DROP TABLE IF EXISTS test_metrics_data;
CREATE TABLE test_metrics_data (
    collected TIMESTAMP,
    value float,
    metric text NOT NULL,
    test integer NOT NULL,
    server text NOT NULL
);

DROP TABLE IF EXISTS test_settings;
CREATE TABLE test_settings (
    server text,
    test integer,
    name text,
    setting text,
    unit text,
    source text,
    boot_val text,
    value text,
    numeric_value numeric,
    numeric_unit text
);

DROP TABLE IF EXISTS test_statements;
CREATE TABLE test_statements (
    server text,
    test integer,
    queryid bigint,
    query text,
    plans bigint,
    total_plan_time double precision,
    min_plan_time double precision,
    max_plan_time double precision,
    mean_plan_time double precision,
    stddev_plan_time double precision,
    calls bigint,
    total_exec_time double precision,
    min_exec_time double precision,
    max_exec_time double precision,
    mean_exec_time double precision,
    stddev_exec_time double precision,
    rows bigint,
    shared_blks_hit bigint,
    shared_blks_read bigint,
    shared_blks_dirtied bigint,
    shared_blks_written bigint,
    local_blks_hit bigint,
    local_blks_read bigint,
    local_blks_dirtied bigint,
    local_blks_written bigint,
    temp_blks_read bigint,
    temp_blks_written bigint,
    blk_read_time double precision,
    blk_write_time double precision,
    wal_records bigint,
    wal_fpi bigint,
    wal_bytes numeric,
    temp_blk_read_time double precision,
    temp_blk_write_time double precision
);

DROP TABLE IF EXISTS test_buffercache;
CREATE TABLE public.test_buffercache (
    server text,
    test integer,
    schemaname text,
    relname text,
    bytes bigint,
    avg_usage numeric,
    max_usage smallint,
    isdirty boolean
);

CREATE INDEX idx_test_metrics_test on test_metrics_data(server,test);

CREATE UNIQUE INDEX idx_server_set on testset(server,set);
ALTER TABLE testset ADD UNIQUE USING INDEX idx_server_set;

CREATE UNIQUE INDEX idx_server_test on tests(server,test);
ALTER TABLE tests ADD UNIQUE USING INDEX idx_server_test;

CREATE UNIQUE INDEX idx_server_test_2 on test_bgwriter(server,test);
ALTER TABLE test_bgwriter ADD UNIQUE USING INDEX idx_server_test_2;

CREATE UNIQUE INDEX idx_server_test_3 on test_stat_database(server,test);
ALTER TABLE test_stat_database ADD UNIQUE USING INDEX idx_server_test_3;

CREATE UNIQUE INDEX idx_server_test_setting ON test_settings (server,test,name);
ALTER TABLE test_settings ADD UNIQUE USING INDEX idx_server_test_setting;

CREATE INDEX idx_test_statio on test_statio(server,test);
CREATE INDEX idx_buffercache on test_buffercache(server,test);

ALTER TABLE test_bgwriter ADD CONSTRAINT testfk FOREIGN KEY (server,test) REFERENCES tests (server,test) MATCH SIMPLE;
ALTER TABLE test_stat_database ADD CONSTRAINT testfk FOREIGN KEY (server,test) REFERENCES tests (server,test) MATCH SIMPLE;
ALTER TABLE test_statio ADD CONSTRAINT testfk FOREIGN KEY (server,test) REFERENCES tests (server,test) MATCH SIMPLE;
ALTER TABLE timing ADD CONSTRAINT testfk FOREIGN KEY (server,test) REFERENCES tests (server,test) MATCH SIMPLE;

DROP VIEW IF EXISTS test_metrics;
CREATE VIEW test_metrics AS
  SELECT tests.test,tests.server,script,scale,clients,
    tps,dbsize,wal_written,collected,value,metric
  FROM test_metrics_data,tests
  WHERE tests.test=test_metrics_data.test AND
    tests.server=test_metrics_data.server
;

-- End-of-run pg_buffercache snapshot, relation grain (dirty and clean rows separate).
DROP VIEW IF EXISTS test_buffercache_detail CASCADE;
CREATE OR REPLACE VIEW test_buffercache_detail AS
SELECT
  tests.server,
  tests.set,
  testset.info,
  tests.test,
  tests.script,
  tests.clients,
  tests.scale,
  pg_size_pretty(tests.dbsize) AS dbsize,
  round(tests.tps) AS tps,
  CASE WHEN (test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req) > 0
    THEN round(extract(epoch FROM (tests.end_time - tests.start_time))
         / (test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req) / 60)
    ELSE 0 END AS min_per_chkp,
  bc.schemaname,
  bc.relname,
  pg_size_pretty(bc.bytes) AS bytes,
  bc.bytes AS bytes_raw,
  CASE WHEN coalesce(tests.dbsize, 0) > 0
    THEN round(100.0 * bc.bytes / tests.dbsize, 2)
    ELSE 0 END AS pct_db,
  CASE WHEN (test_stat_database.blks_hit + test_stat_database.blks_read) > 0
    THEN round(100.0 * test_stat_database.blks_hit
         / (test_stat_database.blks_hit + test_stat_database.blks_read), 2)
    ELSE 0 END AS hit_pct,
  bc.avg_usage,
  bc.max_usage,
  bc.isdirty,
  CASE WHEN bc.isdirty THEN 100.0 ELSE 0.0 END AS dirty_pct_row
FROM test_buffercache bc
JOIN tests ON bc.test = tests.test AND bc.server = tests.server
JOIN testset ON testset.server = tests.server AND testset.set = tests.set
LEFT JOIN test_stat_database ON
  tests.test = test_stat_database.test AND tests.server = test_stat_database.server
LEFT JOIN test_bgwriter ON
  tests.test = test_bgwriter.test AND tests.server = test_bgwriter.server
;

-- Test-level buffercache rollup: byte-weighted avg usagecount, % dirty of
-- occupied cache, and unused_pct of shared_buffers (NULL relname = empty slots).
DROP VIEW IF EXISTS test_buffercache_summary CASCADE;
CREATE OR REPLACE VIEW test_buffercache_summary AS
WITH usage_detail AS (
  SELECT server, test, schemaname, relname, bytes, avg_usage, isdirty
  FROM test_buffercache
  GROUP BY server, test, schemaname, relname, bytes, avg_usage, max_usage, isdirty
),
rolled AS (
  SELECT
    server,
    test,
    sum(CASE WHEN relname IS NOT NULL THEN bytes ELSE 0 END) AS cached,
    sum(CASE WHEN relname IS NULL THEN bytes ELSE 0 END) AS empty,
    bool_or(relname IS NULL) AS captured_empty,
    round(sum(CASE WHEN relname IS NOT NULL THEN avg_usage * bytes ELSE 0 END)
          / nullif(sum(CASE WHEN relname IS NOT NULL THEN bytes ELSE 0 END), 0), 2) AS avg_usage,
    round(100.0 * sum(CASE WHEN isdirty THEN bytes ELSE 0 END)
          / nullif(sum(CASE WHEN relname IS NOT NULL THEN bytes ELSE 0 END), 0), 2) AS dirty_pct
  FROM usage_detail
  GROUP BY server, test
),
shared AS (
  SELECT server, test,
    CASE
      WHEN unit = '8kB' THEN setting::numeric * 8192
      WHEN unit = 'kB' THEN setting::numeric * 1024
      ELSE setting::numeric
    END AS shared_bytes
  FROM test_settings
  WHERE name = 'shared_buffers'
)
SELECT
  r.server,
  r.test,
  r.cached,
  r.empty,
  r.avg_usage,
  r.dirty_pct,
  -- Prefer measured empty slots; legacy runs never stored them so fall back to
  -- shared_buffers - cached (includes catalog/toast/other DB, still flags oversize).
  round(100.0 * CASE
      WHEN r.captured_empty THEN r.empty
      ELSE greatest(coalesce(s.shared_bytes, 0) - r.cached, 0)
    END / nullif(coalesce(s.shared_bytes, r.cached + r.empty), 0), 2) AS unused_pct
FROM rolled r
LEFT JOIN shared s ON s.server = r.server AND s.test = r.test
;

DROP VIEW IF EXISTS test_stats CASCADE;
CREATE OR REPLACE VIEW test_stats AS
WITH test_wrap AS
  (SELECT *,
      CASE WHEN extract(epoch FROM (end_time - start_time))::bigint<1
          THEN 1::bigint ELSE extract(epoch FROM (end_time - start_time))::bigint END AS seconds
   FROM TESTS)
SELECT
  testset.set, testset.info, server.server,script,scale,clients,multi,rate_limit,test_wrap.test,
  round(dbsize / (1024 * 1024)) as dbsize_mb,
  round(tps) as tps, max_latency,
  round(blks_hit           * 8192 / seconds) AS hit_Bps,
  round(blks_read          * 8192 / seconds) AS read_Bps,
  round(buffers_checkpoint * 8192 / seconds) AS check_Bps,
  round(buffers_clean      * 8192 / seconds) AS clean_Bps,
  round(buffers_backend    * 8192 / seconds) AS backend_Bps,
  round(wal_written / seconds) AS wal_written_Bps,
  CASE WHEN (blks_hit + blks_read) > 0
      THEN round(100.0 * blks_hit / (blks_hit + blks_read),2)
      ELSE 0 END AS blk_cached_pct,
  CASE WHEN (buffers_checkpoint + buffers_clean + buffers_backend + buffers_alloc)  > 0
      THEN round(100.0 * buffers_alloc / (buffers_checkpoint + buffers_clean + buffers_backend + buffers_alloc),2) 
      ELSE 0 END AS blk_read_pct,
  buf.cached, buf.empty, buf.avg_usage, buf.dirty_pct, buf.unused_pct,
  max_dirty,
  server_version,
  server_info,
  server_num_proc,
  test_wrap.server_mem_gb,
  server_disk_gb,
  server_details
FROM
  test_wrap
  FULL OUTER JOIN test_bgwriter ON
      test_wrap.test=test_bgwriter.test AND test_wrap.server=test_bgwriter.server
  FULL OUTER JOIN test_stat_database ON
      test_wrap.test=test_stat_database.test AND test_wrap.server=test_stat_database.server
  JOIN testset ON testset.set=test_wrap.set and testset.server=test_wrap.server
  LEFT JOIN test_buffercache_summary buf ON
      buf.test=test_wrap.test AND buf.server=test_wrap.server
  FULL OUTER JOIN server on test_wrap.server=server.server
ORDER BY server,set,info,script,scale,clients,test_wrap.test
;

DROP VIEW IF EXISTS test_metric_summary;
CREATE VIEW test_metric_summary AS
  WITH ts AS (
    SELECT test_stats.info,test_stats.server,test_stats.set,
      test_stats.script,test_stats.scale,test_stats.clients,
      test_stats.multi,test_stats.rate_limit,test_stats.test,test_stats.tps,
      hit_bps,read_bps,check_bps,clean_bps,backend_bps,wal_written_bps,dbsize_mb,
      server_num_proc,server_mem_gb,server_disk_gb
    FROM test_stats
    ORDER BY test_stats.server,test_stats.set,
      test_stats.script,test_stats.scale,test_stats.clients,test_stats.multi,test_stats.rate_limit,test_stats.test)
  SELECT ts.server,ts.set,ts.script,ts.scale,ts.clients,ts.test,ts.multi,ts.rate_limit,ts.tps,
    hit_bps,read_bps,check_bps,clean_bps,backend_bps,wal_written_bps,dbsize_mb,
    server_num_proc,server_mem_gb,server_disk_gb,
    round(100.0 * dbsize_mb / 1024 / server_mem_gb) AS ram_pct,
    metric,min(value) as min,round(avg(value)) as avg,max(value) as max
  FROM ts
  JOIN test_metrics_data ON ts.test=test_metrics_data.test AND ts.server=test_metrics_data.server
  GROUP BY test_metrics_data.metric,ts.server,ts.set,ts.info,ts.script,ts.scale,ts.clients,ts.multi,ts.rate_limit,ts.test,ts.tps,
    hit_bps,read_bps,check_bps,clean_bps,backend_bps,wal_written_bps,dbsize_mb,
    server_num_proc,server_mem_gb,server_disk_gb
  ORDER BY test_metrics_data.metric,ts.server,ts.set,ts.info,ts.script,ts.scale,ts.clients,ts.multi,ts.rate_limit,ts.test,ts.tps,
    hit_bps,read_bps,check_bps,clean_bps,backend_bps,wal_written_bps,dbsize_mb,
    server_num_proc,server_mem_gb,server_disk_gb;

DROP TABLE IF EXISTS metrics_info;
CREATE TABLE metrics_info (
  uname text,
  metric text,
  category text,
  multi numeric,
  metric_label text,
  units text,
  style text,
  visibility int,
  prefix text,
  scale text
);

CREATE UNIQUE INDEX metrics_info_uname_metric ON metrics_info (uname, metric);

DROP VIEW IF EXISTS test_metrics_decode;
CREATE OR REPLACE VIEW test_metrics_decode AS
SELECT
  d.server,
  d.test,
  d.metric,
  CASE WHEN mi.prefix='disk' THEN split_part(d.metric,'_',1) ELSE '' END AS disk,
  CASE WHEN mi.metric_label IS null THEN d.metric ELSE mi.metric_label END AS label,
  d.collected,
  CASE WHEN mi.multi IS null THEN d.value ELSE d.value * mi.multi END AS value,
  CASE WHEN mi.multi IS null THEN pg_size_pretty(d.value::int8) ELSE
    pg_size_pretty((d.value * mi.multi)::int8) END AS value_p,
  mi.units,
  mi.category AS cat,
  mi.visibility AS vis
FROM
  tests t,test_metrics_data d
  LEFT OUTER JOIN metrics_info mi ON 
    (d.metric=mi.metric OR (mi.prefix='disk' AND d.metric LIKE ('%' || mi.metric)))
WHERE
  t.server=d.server AND t.test=d.test AND
  (mi.uname=t.uname OR mi.uname IS null OR mi.uname='Database')
--ORDER BY t.server,t.test,d.metric,d.collected
;

--
-- Convert hex value to a decimal one.  It's possible to do this using
-- undocumented features of the bit type, such as:
--
--     "SELECT 'xff'::text::bit(8)::int;"
--
-- This function relies on that only to convert single hex digits, meaning
-- it handles abitrarily large numbers too.  The code is inspired by the hex
-- to decimal examples at http://postgres.cz and is not case sensitive.
--
-- Sample tests:
--
-- SELECT hex_to_dec('FF');
-- SELECT hex_to_dec('ffff');
-- SELECT hex_to_dec('FFff');
-- SELECT hex_to_dec('FFFFFFFFFFFFFFFF');
--
CREATE OR REPLACE FUNCTION hex_to_dec (text)
RETURNS numeric AS
$$
DECLARE 
    r numeric;
    i int;
    digit int;
BEGIN
    r := 0;
    FOR i in 1..length($1) LOOP 
        EXECUTE E'SELECT x\''||substring($1 from i for 1)|| E'\'::integer' INTO digit;
        r := r * 16 + digit;
        END LOOP;
    RETURN r;
END
;
$$ LANGUAGE plpgsql IMMUTABLE
;

--
-- Process the output from pg_current_xlog_location() or
-- pg_current_xlog_insert_location() and return a WAL Logical Serial Number
-- from that information.  That represents an always incrementing offset
-- within the WAL stream, proportional to how much data has been written
-- there.  The input will look like '2/13BDE690'.
--
-- Sample use:
--
-- SELECT wal_lsn(pg_current_xlog_location());
-- SELECT wal_lsn(pg_current_xlog_insert_location());
--
-- There's no error checking here.  If you input a hex string without a "/"
-- in it, the function will process it without complaint, returning a large
-- number as if that were the left hand side of a valid pair.
--
CREATE OR REPLACE FUNCTION wal_lsn (text)
RETURNS numeric AS $$
SELECT hex_to_dec(split_part($1,'/',1)) * 16 * 1024 * 1024 * 255
    + hex_to_dec(split_part($1,'/',2));
$$ language sql
;

COMMIT;
