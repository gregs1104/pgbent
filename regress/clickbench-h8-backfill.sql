-- Replace cb_h6 with cb_h8 on full-suite ClickBench artifacts.
-- Recomputes cb_h4 / cb_h8 (Hot 4 / Hot 8) from artifacts.queries
-- (hot = min(try2, try3)). Prefer util/results-parse for new rows
-- (also stamps cb_c8 / cb_c6 / cb16_score).
-- Safe to re-run.

WITH qset AS (
  SELECT * FROM (VALUES
    (6), (13), (14), (15), (19), (33), (34), (35)
  ) AS v(q)
),
hots AS (
  SELECT
    t.server,
    t.test,
    qs.q,
    LEAST(
      (t.artifacts->'queries'->(qs.q - 1)->>1)::double precision,
      (t.artifacts->'queries'->(qs.q - 1)->>2)::double precision
    ) AS hot
  FROM tests t
  CROSS JOIN qset qs
  WHERE t.script LIKE 'clickbench%'
    AND t.script NOT LIKE 'clickbench-load%'
    AND t.artifacts ? 'queries'
    AND jsonb_array_length(t.artifacts->'queries') >= 35
),
sums AS (
  SELECT
    server,
    test,
    round(sum(hot) FILTER (WHERE q IN (19, 33, 34, 35)))::int AS cb_h4,
    round(sum(hot))::int AS cb_h8,
    count(*) FILTER (WHERE hot IS NULL) AS missing
  FROM hots
  GROUP BY server, test
),
upd AS (
  UPDATE tests AS t
  SET artifacts = (t.artifacts - 'cb_h6')
    || jsonb_build_object('cb_h4', s.cb_h4, 'cb_h8', s.cb_h8)
  FROM sums s
  WHERE t.server = s.server
    AND t.test = s.test
    AND s.missing = 0
  RETURNING t.server, t.test, s.cb_h4, s.cb_h8
)
SELECT * FROM upd ORDER BY server, test;
