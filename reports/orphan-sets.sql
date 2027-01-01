-- Test sets with no matching tests, plus the inverse mismatch.
--
-- cleanup_* scripts delete tests and their child rows. They leave the
-- testset row behind. The latest set on each server is out of bounds:
-- newset inserts that row before the first test lands, and a live run
-- owns it.
--
-- Report only. Do not delete from this file until the empty-set list
-- has been reviewed.
--
--   psql -d results -f reports/orphan-sets.sql

\pset null ''

-- Sets that no test points at, excluding each server's latest set.
SELECT
  ts.server,
  ts.set,
  ts.info,
  ts.category
FROM testset ts
JOIN (
  SELECT server, max(set) AS max_set
  FROM testset
  GROUP BY server
) latest ON latest.server = ts.server
WHERE ts.set <> latest.max_set
  AND NOT EXISTS (
    SELECT 1
    FROM tests t
    WHERE t.server = ts.server
      AND t.set = ts.set
  )
ORDER BY ts.server, ts.set;

-- Tests whose set row is missing. Should stay empty on a healthy DB.
SELECT
  t.server,
  t.set,
  count(*) AS tests,
  min(t.test) AS first_test,
  max(t.test) AS last_test
FROM tests t
WHERE NOT EXISTS (
  SELECT 1
  FROM testset ts
  WHERE ts.server = t.server
    AND ts.set = t.set
)
GROUP BY t.server, t.set
ORDER BY t.server, t.set;
