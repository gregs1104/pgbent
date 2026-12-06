-- Abbey Hot 8 before/after: stock Darwin libc vs builtin C.UTF-8 pin.
-- Platform validation only — not the CPU board.
-- Output: q, stock_s, pin_s, ratio, stock_set, pin_set
-- Hot 8 = Q6/13/14/15/19/33/34/35

WITH stock_sets AS (
  SELECT
    ts.server,
    ts.set,
    row_number() OVER (
      PARTITION BY ts.server
      ORDER BY ts.set DESC
    ) AS rn
  FROM testset ts
  WHERE ts.server = 'abbey'
    AND ts.info LIKE 'ClickBench faces — all 43 hot%'
    AND (
      ts.info LIKE '%stock Darwin%'
      OR ts.info LIKE '%collation=libc/%'
      OR (
        ts.info LIKE '%en_US.UTF-8%'
        AND ts.info NOT LIKE '%collation=builtin%'
      )
    )
),
pin_sets AS (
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
  WHERE ts.server = 'abbey'
    AND ts.info LIKE 'ClickBench faces — all 43 hot%'
),
stock_faces AS (
  SELECT
    (regexp_replace(t.script, '^cb-', ''))::int AS q,
    (t.artifacts->>'hot_geomean')::double precision AS hot_s,
    t.set
  FROM tests t
  JOIN stock_sets ss
    ON ss.server = t.server
   AND ss.set = t.set
   AND ss.rn = 1
  WHERE t.server = 'abbey'
    AND t.script ~ '^cb-(6|13|14|15|19|33|34|35)$'
    AND t.end_time IS NOT NULL
    AND t.artifacts ? 'hot_geomean'
),
pin_faces AS (
  SELECT
    (regexp_replace(t.script, '^cb-', ''))::int AS q,
    (t.artifacts->>'hot_geomean')::double precision AS hot_s,
    t.set
  FROM tests t
  JOIN pin_sets ps
    ON ps.server = t.server
   AND ps.set = t.set
   AND ps.rn = 1
  WHERE t.server = 'abbey'
    AND t.script ~ '^cb-(6|13|14|15|19|33|34|35)$'
    AND t.end_time IS NOT NULL
    AND t.artifacts ? 'hot_geomean'
)
SELECT
  s.q,
  round(s.hot_s::numeric, 3) AS stock_s,
  round(p.hot_s::numeric, 3) AS pin_s,
  round((s.hot_s / NULLIF(p.hot_s, 0))::numeric, 2) AS ratio,
  s.set AS stock_set,
  p.set AS pin_set
FROM stock_faces s
JOIN pin_faces p ON p.q = s.q
ORDER BY s.q;
