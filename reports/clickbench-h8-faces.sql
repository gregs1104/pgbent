-- Hot 8 (cb-h8) faces from the published work_mem=16GB pin set.
-- One row per (server, q): hot seconds + average package watts.
-- Q6/13/14/15/19/33/34/35 (warm Memory mark: parallel / large work_mem).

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
    coalesce(nullif(btrim(t.server_cpu), ''), srv.server_cpu) AS cpu,
    t.set,
    (regexp_replace(t.script, '^cb-', ''))::int AS q,
    t.test,
    (t.artifacts->>'hot_geomean')::double precision AS hot_s,
    t.start_time,
    t.end_time
  FROM tests t
  JOIN face_sets fs
    ON fs.server = t.server
   AND fs.set = t.set
   AND fs.rn = 1
  JOIN server srv ON srv.server = t.server
  WHERE t.script ~ '^cb-(6|13|14|15|19|33|34|35)$'
    AND t.end_time IS NOT NULL
    AND t.artifacts ? 'hot_geomean'
)
SELECT
  f.server,
  f.cpu,
  f.set,
  f.q,
  f.test,
  round(f.hot_s::numeric, 3) AS hot_s,
  round(pwr.avg_w::numeric, 1) AS avg_w
FROM faces f
LEFT JOIN LATERAL (
  SELECT
    avg(
      CASE
        WHEN d.metric = 'Combined_Power_mW' THEN d.value * 0.001
        ELSE d.value
      END
    ) AS avg_w
  FROM test_metrics_data d
  WHERE d.server = f.server
    AND d.test = f.test
    AND d.metric IN ('PkgWatt', 'Combined_Power_mW', 'soc_pkg_power2_input')
    AND d.collected >= f.start_time
    AND d.collected <= f.end_time
) pwr ON true
ORDER BY f.q, f.server;
