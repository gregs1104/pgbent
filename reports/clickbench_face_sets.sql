-- Shared face-set ranking for ClickBench CPU board reports.
-- Prefer builtin/C.UTF-8 (or any collation=builtin) fairness pins; never pick
-- stock-Darwin / libc linguistic cells for the CPU leaderboard — those stay
-- in the DB for platform validation (see clickbench-faces-stock-darwin.sql).
--
-- Include via: \i reports/clickbench_face_sets.sql  (psql) or string-concat in Python.
-- Standalone CTE name: face_sets (rn = 1 is the published CPU cell per server).

SELECT
  ts.server,
  ts.set,
  ts.info,
  row_number() OVER (
    PARTITION BY ts.server
    ORDER BY
      CASE
        -- Stock Darwin / libc linguistic: keep for validation, not CPU board
        WHEN ts.info LIKE '%stock Darwin%' THEN 90
        WHEN ts.info LIKE '%collation=libc/%' THEN 90
        WHEN ts.info LIKE '%en_US.UTF-8%'
          AND ts.info NOT LIKE '%collation=builtin%' THEN 90
        -- Honest CPU pin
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
