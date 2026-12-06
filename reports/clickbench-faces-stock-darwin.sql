-- Platform validation: stock Darwin libc locale ClickBench faces (not the CPU board).
-- Keeps the out-of-box Mac cliffs (Q6/13/14/15 especially) auditable after the
-- published leaderboard moves to collation=builtin/C.UTF-8.
--
-- Tag stock cells in testset.info with collation=libc/… and/or "(stock Darwin)"
-- so reports/clickbench_face_sets.sql ranks them out of the CPU board (rn→90).

WITH stock_sets AS (
  SELECT
    ts.server,
    ts.set,
    ts.info,
    row_number() OVER (
      PARTITION BY ts.server
      ORDER BY ts.set DESC
    ) AS rn
  FROM testset ts
  WHERE ts.info LIKE 'ClickBench faces — all 43 hot%'
    AND (
      ts.info LIKE '%stock Darwin%'
      OR ts.info LIKE '%collation=libc/%'
      OR (
        ts.info LIKE '%en_US.UTF-8%'
        AND ts.info NOT LIKE '%collation=builtin%'
      )
    )
),
faces AS (
  SELECT
    t.server,
    t.set,
    (regexp_replace(t.script, '^cb-', ''))::int AS q,
    (t.artifacts->>'hot_geomean')::double precision AS hot_s
  FROM tests t
  JOIN stock_sets ss
    ON ss.server = t.server
   AND ss.set = t.set
   AND ss.rn = 1
  WHERE t.script ~ '^cb-[0-9]+$'
    AND t.end_time IS NOT NULL
    AND t.artifacts ? 'hot_geomean'
)
SELECT
  q,
  round(hot_s::numeric, 3) AS abbey_stock_s,
  set AS abbey_stock_set
FROM faces
WHERE server = 'abbey'
ORDER BY q;
