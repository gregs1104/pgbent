DROP VIEW IF EXISTS write_internals;
CREATE OR REPLACE VIEW write_internals AS
 SELECT
  tests.server,
  tests.test,
  tests.set AS batch_id,
  testset.info AS batch,
  testset.category AS category,
  tests.server || ' - ' || tests.set::text  || ' - ' || tests.test::text AS ref_info,
  to_char(end_time,'YYYY/MM/DD') AS run,
  tests.server_cpu AS cpu,
  tests.server_mem_gb AS mem_gb,
  tests.server_disk AS disk,
  tests.server_os_release AS os_rel,
  substring(server_version,1,16) AS server_ver,
  tests.conn_method AS conn,
  tests.client_info AS client,
  script,
  clients,
  scale,
  tests.multi AS multi,
  CASE WHEN jsonb_exists(artifacts, 'node_count')
    THEN (artifacts->'node_count')::numeric ELSE 0 END AS nodes,
  round(dbsize / 1024 / 1024 / 1024,1) AS db_gb,
  tps,  avg_latency, percentile_90_latency, max_latency, rate_limit,
  round(extract(epoch from (tests.end_time - tests.start_time))/60/60,2) as hours,

  -- OSM scoreboard: kNodes/s over relation load + polygon/line indexes.
  -- Omits node/way (cache) and point/roads (short, noisy).
  CASE WHEN jsonb_exists(artifacts, 'node_count')
      AND jsonb_exists(artifacts, 'relation_seconds')
      AND jsonb_exists(artifacts, 'planet_osm_polygon')
      AND jsonb_exists(artifacts, 'planet_osm_line')
      AND ((artifacts->'relation_seconds')::numeric
         + (artifacts->'planet_osm_polygon')::numeric
         + (artifacts->'planet_osm_line')::numeric) > 0
    THEN round((artifacts->'node_count')::numeric / (
              (artifacts->'relation_seconds')::numeric +
              (artifacts->'planet_osm_polygon')::numeric +
              (artifacts->'planet_osm_line')::numeric) / 1000, 0)
    ELSE 0 END AS score_kips,
  CASE WHEN jsonb_exists(artifacts, 'node_count') AND jsonb_exists(artifacts, 'overall')
    THEN round((artifacts->'node_count')::numeric / (artifacts->'overall')::numeric / 1000,0)
    ELSE 0 END AS overall_kips,
  CASE WHEN
      jsonb_exists(artifacts, 'node_count') AND
      jsonb_exists(artifacts, 'planet_osm_polygon') AND
      jsonb_exists(artifacts, 'planet_osm_line') AND
      jsonb_exists(artifacts, 'planet_osm_point') AND
      jsonb_exists(artifacts, 'planet_osm_roads')
    THEN round((artifacts->'node_count')::numeric / 4 / 1000 / (
              (artifacts->'planet_osm_polygon')::numeric +
              (artifacts->'planet_osm_line')::numeric +
              (artifacts->'planet_osm_point')::numeric +
              (artifacts->'planet_osm_roads')::numeric)
              ,0)
    ELSE 0 END AS index_kips,
  CASE WHEN jsonb_exists(artifacts, 'node_count') AND jsonb_exists(artifacts, 'planet_osm_polygon')
    THEN round((artifacts->'node_count')::numeric / (artifacts->'planet_osm_polygon')::numeric / 1000,0)
    ELSE 0 END AS polygon_kips,
  CASE WHEN jsonb_exists(artifacts, 'node_count') AND jsonb_exists(artifacts, 'planet_osm_line')
    THEN round((artifacts->'node_count')::numeric / (artifacts->'planet_osm_line')::numeric / 1000,0)
    ELSE 0 END AS line_kips,
  CASE WHEN jsonb_exists(artifacts, 'node_count') AND jsonb_exists(artifacts, 'planet_osm_point')
    THEN round((artifacts->'node_count')::numeric / (artifacts->'planet_osm_point')::numeric / 1000,0)
    ELSE 0 END AS point_kips,
  CASE WHEN jsonb_exists(artifacts, 'node_count') AND jsonb_exists(artifacts, 'node_seconds')
    THEN round((artifacts->'node_count')::numeric / 1000 / (artifacts->'node_seconds')::numeric,0)
    ELSE 0 END AS node_kps,
  CASE WHEN jsonb_exists(artifacts, 'way_count') AND jsonb_exists(artifacts, 'way_seconds')
    THEN round((artifacts->'way_count')::numeric / 1000 / (artifacts->'way_seconds')::numeric,0)
    ELSE 0 END AS way_kps,
  CASE WHEN
      jsonb_exists(artifacts, 'relation_count') AND
      jsonb_exists(artifacts, 'relation_seconds')
    THEN round((artifacts->'relation_count')::numeric /
           (artifacts->'relation_seconds')::numeric,0)
    ELSE 0 END AS rel_ps,

  (SELECT round(numeric_value / 1024 / 1024 / 1024,1) FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='shared_buffers') AS shared_gb,
  (SELECT round(numeric_value / 1024 / 1024 / 1024,1) FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='maintenance_work_mem') AS maint_gb,
  (SELECT round(test_settings.numeric_value / 1024 / 1024 / 1024,1) FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='max_wal_size') AS max_wal_gb,
  (SELECT test_settings.numeric_value FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='max_parallel_workers_per_gather') AS w_p_g,
  (SELECT test_settings.numeric_value FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='max_parallel_maintenance_workers') AS p_m_w,
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='data_checksums') AS csum,
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='fsync') AS fsync,
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='wal_level') AS wal_level,
  (SELECT test_settings.setting::integer / 60 FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='checkpoint_timeout') AS timeout,
  -- Durability / I/O / parallelism tunables carried through to submission.
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='full_page_writes') AS fpw,
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='synchronous_commit') AS sync_commit,
  (SELECT test_settings.numeric_value FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='max_parallel_workers') AS p_workers,
  (SELECT test_settings.numeric_value FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='effective_io_concurrency') AS eic,
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='io_method') AS io_method,
  (SELECT test_settings.numeric_value FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='io_workers') AS io_workers,
  -- Cross-version AIO pool size (cbc-best convention): PG19 io_max_workers,
  -- else PG18's single io_workers. Gather is already w_p_g above.
  (SELECT coalesce(
      max(CASE WHEN name='io_max_workers' THEN numeric_value END),
      max(CASE WHEN name='io_workers' THEN numeric_value END))
    FROM test_settings
    WHERE server=tests.server AND test=tests.test
      AND name IN ('io_max_workers','io_workers')) AS io_max_workers,
  (SELECT round(test_settings.numeric_value / 1024 / 1024) FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='work_mem') AS work_mem_mb,
  (SELECT test_settings.setting FROM test_settings WHERE
    test_settings.server=tests.server AND test_settings.test=tests.test AND
    test_settings.name='jit') AS jit,
  CASE WHEN
    (test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req) > 0
    THEN round(100::numeric * test_bgwriter.checkpoints_timed/(test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req))
    ELSE 100 END AS timed_pct,
  CASE WHEN
    (test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req) > 0
    THEN round(extract(epoch from (tests.end_time - tests.start_time)) / (test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req) / 60,1)
    ELSE 0 END AS chkp_mins,
  round(60*60*buffers_checkpoint * 8192 / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024) as chkp_mbph,
  round(60*60*buffers_clean * 8192 / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024) as clean_mbph,
  round(60*60*buffers_backend * 8192 / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024) as backend_mbph,
  -- Relation extends (pg_stat_io, PG16+): new pages added via shared buffers
  -- (CTAS, COPY). Overlaps backend_mbph (same blocks, written again on
  -- eviction), so do not add the two. CREATE INDEX / CLUSTER bulk writes
  -- are NOT counted by pg_stat_io (smgr bulk-write path); use disk MB/s.
  round(60*60*buffers_extend * 8192 / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024) as extend_mbph,
--pg_size_pretty(round(60*60*buffers_checkpoint * 8192 / extract(epoch from (tests.end_time - tests.start_time)))::bigint) as chkp_bph,
--pg_size_pretty(round(60*60*buffers_clean * 8192 / extract(epoch from (tests.end_time - tests.start_time)))::bigint) as clean_bph,
--  pg_size_pretty(round(buffers_checkpoint * 8192 / extract(epoch from (tests.end_time - tests.start_time)))::bigint) as chkp_bytes_per_sec,
--  60*60*(test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req) / extract(epoch from (tests.end_time - tests.start_time))::bigint as chkp_per_hour,
--  test_bgwriter.checkpoints_timed + test_bgwriter.checkpoints_req as chkpts,
--  test_bgwriter.checkpoints_timed as timed,test_bgwriter.checkpoints_req as req,
  CASE WHEN
    (test_bgwriter.buffers_checkpoint + test_bgwriter.buffers_clean) > 0
    THEN round(100::numeric * test_bgwriter.buffers_clean/(test_bgwriter.buffers_checkpoint + test_bgwriter.buffers_clean))
    ELSE 100 END AS cleaned_pct,
  max_dirty,
  buf.avg_usage,
  buf.dirty_pct,
  buf.unused_pct,
  round(100.0 * blks_hit / (blks_read + blks_hit)) as hit_pct,
  round(blks_hit * 8192 / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024,1) AS hit_mbps,
  round(blks_read * 8192 / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024,1) AS read_mbps,
  -- Sort/hash spill files written (pg_stat_database.temp_bytes), averaged
  -- over the whole run; a spill burst is much faster than this.
  round(temp_bytes / extract(epoch from (tests.end_time - tests.start_time)) / 1024 / 1024,1) AS temp_mbps,
--  pg_size_pretty(round(wal_written / extract(epoch from (tests.end_time - tests.start_time)))::bigint) AS wal_bps,
  round(wal_written / 1024 / 1024 / extract(epoch from (tests.end_time - tests.start_time)),1) AS wal_mbps,
  dbdev.db_disks,
  -- Disk MB/s: sum the database's devices (dbdev below) each second, then
  -- avg / max over seconds, so stripes (Abbey disk5+disk7, md members)
  -- report the aggregate while OSM source, temp, and root/log disks on the
  -- same host stay out. Darwin diskN_MB/s is read+write combined, so it
  -- feeds both the read and write columns. Linux device rows in one sample
  -- differ by microseconds, hence the date_trunc. Count samples per device
  -- metric in that second and drop the second when any count is over 1:
  -- two iostat samples in one truncated second would otherwise sum into a
  -- false peak (siren CBC selectr test 3698: 8.4+8.4 → 16.8 GB/s).
  (
  SELECT round(avg(sec_mbps)) FROM (
    SELECT sum(dev_mbps) AS sec_mbps FROM (
      SELECT date_trunc('second', d.collected) AS sec, d.metric,
             count(*) AS n, sum(d.value) AS dev_mbps
      FROM test_metrics_data d
      WHERE tests.server=d.server AND tests.test=d.test AND
        (d.metric ~ '^disk[0-9]+_MB/s$' OR d.metric LIKE '%\_wMB/s') AND
        split_part(d.metric, '_', 1) = ANY(dbdev.devs)
      GROUP BY 1, 2
    ) per_dev
    GROUP BY sec
    HAVING max(n) = 1) s
  ) AS avg_write_MBps,
  (
  SELECT round(max(sec_mbps)) FROM (
    SELECT sum(dev_mbps) AS sec_mbps FROM (
      SELECT date_trunc('second', d.collected) AS sec, d.metric,
             count(*) AS n, sum(d.value) AS dev_mbps
      FROM test_metrics_data d
      WHERE tests.server=d.server AND tests.test=d.test AND
        (d.metric ~ '^disk[0-9]+_MB/s$' OR d.metric LIKE '%\_wMB/s') AND
        split_part(d.metric, '_', 1) = ANY(dbdev.devs)
      GROUP BY 1, 2
    ) per_dev
    GROUP BY sec
    HAVING max(n) = 1) s
  ) AS max_write_MBps,
  (
  SELECT round(avg(sec_mbps)) FROM (
    SELECT sum(dev_mbps) AS sec_mbps FROM (
      SELECT date_trunc('second', d.collected) AS sec, d.metric,
             count(*) AS n, sum(d.value) AS dev_mbps
      FROM test_metrics_data d
      WHERE tests.server=d.server AND tests.test=d.test AND
        (d.metric ~ '^disk[0-9]+_MB/s$' OR d.metric LIKE '%\_rMB/s') AND
        split_part(d.metric, '_', 1) = ANY(dbdev.devs)
      GROUP BY 1, 2
    ) per_dev
    GROUP BY sec
    HAVING max(n) = 1) s
  ) AS avg_read_MBps,
  (
  SELECT round(max(sec_mbps)) FROM (
    SELECT sum(dev_mbps) AS sec_mbps FROM (
      SELECT date_trunc('second', d.collected) AS sec, d.metric,
             count(*) AS n, sum(d.value) AS dev_mbps
      FROM test_metrics_data d
      WHERE tests.server=d.server AND tests.test=d.test AND
        (d.metric ~ '^disk[0-9]+_MB/s$' OR d.metric LIKE '%\_rMB/s') AND
        split_part(d.metric, '_', 1) = ANY(dbdev.devs)
      GROUP BY 1, 2
    ) per_dev
    GROUP BY sec
    HAVING max(n) = 1) s
  ) AS max_read_MBps,
  -- Average queue depth: each second take the deepest aqu-sz across the
  -- database devices, then average those (Mac has no aqu-sz → NULL).
  (
  SELECT round(avg(sec_aqu)::numeric, 1)
  FROM (
    SELECT max(d.value) AS sec_aqu
    FROM test_metrics_data d
    WHERE
      tests.server = d.server AND
      tests.test = d.test AND
      d.metric LIKE '%\_aqu-sz' ESCAPE '\' AND
      split_part(d.metric, '_', 1) = ANY(dbdev.devs)
    GROUP BY date_trunc('second', d.collected)
  ) s
  ) AS aqu_sz,
  (
  SELECT
      CASE WHEN mi.multi IS null THEN avg(d.value) ELSE avg(d.value * mi.multi) END
  FROM test_metrics_data d
      LEFT OUTER JOIN metrics_info mi ON
        (d.metric=mi.metric OR (mi.prefix='disk' AND d.metric LIKE ('%%' || mi.metric)))
  WHERE
    tests.server=d.server AND
    tests.test=d.test AND
    (d.metric='PkgWatt' OR d.metric='Combined_Power_mW' OR d.metric='soc_pkg_power2_input')
  GROUP BY mi.multi,d.metric
  ) AS avg_package_watts,
  (SELECT
      CASE WHEN mi.multi IS null THEN max(d.value) ELSE max(d.value * mi.multi) END
  FROM test_metrics_data d
      LEFT OUTER JOIN metrics_info mi ON
        (d.metric=mi.metric OR (mi.prefix='disk' AND d.metric LIKE ('%%' || mi.metric)))
  WHERE
    tests.server=d.server AND
    tests.test=d.test AND
    (d.metric='PkgWatt' OR d.metric='Combined_Power_mW' OR d.metric='soc_pkg_power2_input')
  GROUP BY mi.multi,d.metric
  ) AS max_package_watts,
  -- 1-second package-power integral over the test window. Watts × Δt ≈ joules.
  (
  SELECT round(sum(x.watts * x.dt)::numeric)
  FROM (
    SELECT
      CASE WHEN d.metric = 'Combined_Power_mW' THEN d.value * 0.001 ELSE d.value END AS watts,
      LEAST(5.0, GREATEST(0.0, extract(epoch FROM (
        coalesce(
          lead(d.collected) OVER (ORDER BY d.collected),
          d.collected + interval '1 second'
        ) - d.collected)))) AS dt
    FROM test_metrics_data d
    WHERE
      tests.server = d.server AND
      tests.test = d.test AND
      d.metric IN ('PkgWatt', 'Combined_Power_mW', 'soc_pkg_power2_input') AND
      d.collected >= tests.start_time AND
      d.collected <= tests.end_time
  ) x
  ) AS package_joules
FROM tests
JOIN server ON tests.server = server.server
JOIN test_bgwriter ON
  tests.test = test_bgwriter.test AND tests.server = test_bgwriter.server
JOIN test_stat_database ON
  tests.test = test_stat_database.test AND tests.server = test_stat_database.server
JOIN testset ON
  testset.set = tests.set AND testset.server = tests.server
LEFT JOIN test_buffercache_summary buf ON
  buf.test = tests.test AND buf.server = tests.server
-- Database devices: tests.db_disks (benchwarmer, data dir + pg_wal +
-- tablespaces). Older rows without it fall back to the test's busiest
-- device, which never mixes in a side disk but undercounts a stripe until
-- db_disks is backfilled (regress/db-disks-backfill.sql).
CROSS JOIN LATERAL (
  SELECT
    coalesce(nullif(btrim(tests.db_disks), ''), busiest.dev) AS db_disks,
    coalesce(string_to_array(nullif(btrim(tests.db_disks), ''), ' '),
             ARRAY[busiest.dev]) AS devs
  FROM (
    SELECT (
      SELECT split_part(m.metric, '_', 1)
      FROM test_metrics_data m
      WHERE m.server = tests.server AND m.test = tests.test AND
        (m.metric ~ '^disk[0-9]+_MB/s$' OR m.metric ~ '_[rw]MB/s$') AND
        nullif(btrim(tests.db_disks), '') IS NULL
      GROUP BY 1 ORDER BY sum(m.value) DESC LIMIT 1) AS dev
  ) busiest
) dbdev
WHERE
  extract(epoch from (tests.end_time - tests.start_time))::bigint > 0
ORDER BY tests.server,tests.server_cpu,tests.server_mem_gb,
  script,
  server_version,tests.set,
  multi,scale,fsync,shared_gb,maint_gb,max_wal_gb,timeout,extract(epoch from (tests.end_time - tests.start_time)) desc;
