-- Per-server package energy for the published ClickBench face pin
-- (work_mem=16GB; prefer parallel=8/jit=off fairness). One row per host:
-- suite kJ = sum of 1-second package integrals over all 43 cb-N faces;
-- h4_kj = same for Hot 4 (Q19/33/34/35). avg/max package watts across those faces.

-- Face ranking: reports/clickbench_face_sets.sql (keep in sync).
WITH face_sets AS (
  SELECT
    ts.server,
    ts.set,
    row_number() OVER (
      PARTITION BY ts.server
      ORDER BY
        CASE
          WHEN ts.info LIKE '%stock Darwin%' THEN 90
          WHEN ts.info LIKE '%collation=libc/%' THEN 90
          WHEN ts.info LIKE '%en_US.UTF-8%'
            AND ts.info NOT LIKE '%collation=builtin%' THEN 90
          WHEN ts.info LIKE '%collation=builtin%'
            AND ts.info LIKE '%work_mem=16GB%'
            AND ts.info LIKE '%parallel=8/jit=off%' THEN 0
          WHEN ts.info LIKE '%collation=builtin%'
            AND ts.info LIKE '%work_mem=16GB%' THEN 1
          WHEN ts.info LIKE '%work_mem=16GB%'
            AND ts.info LIKE '%parallel=8/jit=off%' THEN 2
          WHEN ts.info LIKE '%work_mem=16GB%' THEN 3
          WHEN ts.info LIKE '%parallel=8/jit=off%' THEN 4
          ELSE 5
        END,
        ts.set DESC
    ) AS rn
  FROM testset ts
  WHERE ts.info LIKE 'ClickBench faces — all 43 hot%'
),
faces AS (
  SELECT
    t.server,
    t.set,
    t.test,
    (regexp_replace(t.script, '^cb-', ''))::int AS q,
    t.start_time,
    t.end_time,
    (t.artifacts->>'hot_geomean')::double precision AS hot_s
  FROM tests t
  JOIN face_sets fs
    ON fs.server = t.server
   AND fs.set = t.set
   AND fs.rn = 1
  WHERE t.script ~ '^cb-[0-9]+$'
    AND t.end_time IS NOT NULL
    AND t.artifacts ? 'hot_geomean'
),
face_power AS (
  SELECT
    f.server,
    f.set,
    f.test,
    f.q,
    f.hot_s,
    pwr.joules,
    pwr.avg_w,
    pwr.max_w
  FROM faces f
  LEFT JOIN LATERAL (
    SELECT
      sum(x.watts * x.dt) AS joules,
      avg(x.watts) AS avg_w,
      max(x.watts) AS max_w
    FROM (
      SELECT
        CASE
          WHEN d.metric = 'Combined_Power_mW' THEN d.value * 0.001
          ELSE d.value
        END AS watts,
        LEAST(5.0, GREATEST(0.0, extract(epoch FROM (
          coalesce(
            lead(d.collected) OVER (ORDER BY d.collected),
            d.collected + interval '1 second'
          ) - d.collected)))) AS dt
      FROM test_metrics_data d
      WHERE d.server = f.server
        AND d.test = f.test
        AND d.metric IN ('PkgWatt', 'Combined_Power_mW', 'soc_pkg_power2_input')
        AND d.collected >= f.start_time
        AND d.collected <= f.end_time
    ) x
  ) pwr ON true
)
SELECT
  fp.server,
  coalesce(nullif(btrim(srv.server_cpu), ''), fp.server) AS cpu,
  fp.set,
  count(*)::int AS n_faces,
  count(*) FILTER (WHERE fp.joules IS NOT NULL AND fp.joules > 0)::int AS n_power,
  round((sum(fp.joules) / 1000.0)::numeric, 1) AS suite_kj,
  round((
    sum(fp.joules) FILTER (WHERE fp.q IN (19, 33, 34, 35)) / 1000.0
  )::numeric, 1) AS h4_kj,
  round(avg(fp.avg_w)::numeric, 1) AS avg_pkg,
  round(max(fp.max_w)::numeric, 1) AS max_pkg
FROM face_power fp
JOIN server srv ON srv.server = fp.server
GROUP BY fp.server, srv.server_cpu, fp.set
ORDER BY fp.server;
