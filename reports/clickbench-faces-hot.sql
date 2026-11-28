-- Per-query hot seconds (min(try2, try3)) from work_mem=16GB ClickBench faces.
-- One row per query; columns are the three farm servers under study.
-- Prefer abbey's fairness pin (parallel=8 / jit=off); keep older 16GB faces
-- as evidence but do not publish them as the comparison pin.

WITH face_sets AS (
  SELECT
    ts.server,
    ts.set,
    ts.info,
    row_number() OVER (
      PARTITION BY ts.server
      ORDER BY
        CASE
          WHEN ts.info LIKE '%parallel=8/jit=off%' THEN 0
          WHEN ts.info = 'ClickBench faces — all 43 hot, work_mem=16GB' THEN 1
          ELSE 2
        END,
        ts.set DESC
    ) AS rn
  FROM testset ts
  WHERE ts.info LIKE 'ClickBench faces — all 43 hot, work_mem=16GB%'
),
faces AS (
  SELECT
    t.server,
    (regexp_replace(t.script, '^cb-', ''))::int AS q,
    (t.artifacts->>'hot_geomean')::double precision AS hot_s,
    t.set
  FROM tests t
  JOIN face_sets fs
    ON fs.server = t.server
   AND fs.set = t.set
   AND fs.rn = 1
  WHERE t.script ~ '^cb-[0-9]+$'
    AND t.end_time IS NOT NULL
    AND t.artifacts ? 'hot_geomean'
)
SELECT
  q,
  round(max(hot_s) FILTER (WHERE server = 'court')::numeric, 3) AS court,
  round(max(hot_s) FILTER (WHERE server = 'twilight')::numeric, 3) AS twilight,
  round(max(hot_s) FILTER (WHERE server = 'abbey')::numeric, 3) AS abbey,
  max(set) FILTER (WHERE server = 'court') AS court_set,
  max(set) FILTER (WHERE server = 'twilight') AS twilight_set,
  max(set) FILTER (WHERE server = 'abbey') AS abbey_set
FROM faces
GROUP BY q
ORDER BY q;
