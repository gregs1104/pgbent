-- cb-h8 hard-query face tests from the published work_mem=16GB pin set.
-- One row per (server, q) for Q6/13/14/15/19/33/34/35.

WITH face_sets AS (
  SELECT
    ts.server,
    ts.set,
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
)
SELECT
  t.server,
  coalesce(nullif(btrim(t.server_cpu), ''), srv.server_cpu) AS cpu,
  t.set,
  (regexp_replace(t.script, '^cb-', ''))::int AS q,
  t.test,
  round(extract(epoch FROM (t.end_time - t.start_time))) AS wall_s,
  round((t.artifacts->>'hot_geomean')::numeric, 3) AS hot_s
FROM tests t
JOIN face_sets fs
  ON fs.server = t.server
 AND fs.set = t.set
 AND fs.rn = 1
JOIN server srv ON srv.server = t.server
WHERE t.script ~ '^cb-(6|13|14|15|19|33|34|35)$'
  AND t.end_time IS NOT NULL
ORDER BY t.server, q;
