-- Top select-range faces by peak disk read throughput.
-- Columns match the lab MULTI ladder readouts; ranked by peak rMB/s.
-- Uses each test's busiest *_rMB/s device (idle disks must not dilute the avg).
-- Requires peak package watts so pre-power twilight Range Scan history drops out.
-- Skips readahead-study cells that briefly shared the select-range name.
--
-- avg busy% (100 - idle), avg sys% and avg aqu-sz are whole-test averages (the
-- aqu-sz is the busiest device's). They show whether a ceiling is CPU (busy
-- near 100, sys% climbing) or the drive (aqu-sz and latency growing). The Mac
-- has no per-device aqu-sz, so that column is NULL there.
--
--   psql -d results -f reports/select-range-best.sql

WITH disk_peaks AS (
  SELECT
    d.server,
    d.test,
    d.metric,
    max(d.value) AS peak
  FROM tests t
  JOIN test_metrics_data d
    ON d.server = t.server
   AND d.test = t.test
  WHERE t.script = 'select-range'
    AND t.end_time IS NOT NULL
    AND (d.metric LIKE '%_rMB/s' OR d.metric = 'disk0_MB/s')
  GROUP BY d.server, d.test, d.metric
),
best_disk AS (
  SELECT DISTINCT ON (server, test)
    server,
    test,
    metric AS rmb_metric,
    CASE
      WHEN metric = 'disk0_MB/s' THEN 'disk0_MB/s'
      ELSE regexp_replace(metric, '_rMB/s$', '_r/s')
    END AS rs_metric,
    CASE
      WHEN metric = 'disk0_MB/s' THEN NULL
      ELSE regexp_replace(metric, '_rMB/s$', '_aqu-sz')
    END AS aqu_metric
  FROM disk_peaks
  ORDER BY server, test, peak DESC
),
per_test AS (
  SELECT
    t.server,
    t.set,
    t.test,
    t.multi,
    t.clients,
    t.scale,
    round((avg(d.value) FILTER (WHERE d.metric = bd.rmb_metric)
           / NULLIF(t.clients, 0))::numeric, 1) AS avg_client_rmb_s,
    round(max(d.value) FILTER (WHERE d.metric = bd.rmb_metric)::numeric, 0)
      AS peak_rmb_s,
    round(avg(d.value) FILTER (WHERE d.metric = bd.rmb_metric)::numeric, 0)
      AS avg_rmb_s,
    round(max(d.value) FILTER (WHERE d.metric = bd.rs_metric)::numeric, 0)
      AS peak_r_s,
    round((100 - avg(d.value) FILTER (WHERE d.metric = 'id'))::numeric, 0)
      AS avg_busy_pct,
    round(avg(d.value) FILTER (WHERE d.metric = 'sy')::numeric, 0)
      AS avg_sys_pct,
    round(avg(d.value) FILTER (WHERE d.metric = bd.aqu_metric)::numeric, 1)
      AS avg_aqu_sz,
    round(max(
      CASE
        WHEN d.metric = 'Combined_Power_mW' THEN d.value * 0.001
        WHEN d.metric IN ('PkgWatt', 'soc_pkg_power2_input') THEN d.value
      END
    )::numeric, 0) AS peak_pkg_watt
  FROM tests t
  JOIN testset ts
    ON ts.server = t.server
   AND ts.set = t.set
  JOIN best_disk bd
    ON bd.server = t.server
   AND bd.test = t.test
  JOIN test_metrics_data d
    ON d.server = t.server
   AND d.test = t.test
  WHERE t.script = 'select-range'
    AND t.end_time IS NOT NULL
    AND coalesce(ts.info, '') NOT LIKE '%readahead%'
  GROUP BY t.server, t.set, t.test, t.multi, t.clients, t.scale, bd.rmb_metric
)
SELECT
  server,
  set,
  multi,
  clients,
  avg_client_rmb_s AS "avg client rMB/s",
  peak_rmb_s AS "peak rMB/s",
  avg_rmb_s AS "avg rMB/s",
  peak_r_s AS "peak r/s",
  avg_busy_pct AS "avg busy%",
  avg_sys_pct AS "avg sys%",
  avg_aqu_sz AS "avg aqu-sz",
  peak_pkg_watt AS "peak PkgWatt"
FROM per_test
WHERE peak_pkg_watt IS NOT NULL
ORDER BY peak_rmb_s DESC, avg_rmb_s DESC, avg_client_rmb_s DESC
LIMIT 10;
