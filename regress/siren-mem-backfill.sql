-- Backfill siren tests.server_mem_gb from the per-test MemTotal sample.
-- Every siren test was stamped with the current chassis size (124), but siren
-- ran its first months at 64GB and the 2023 OSM memory study pulled DIMMs to
-- 16 / 32 / 64GB (sets 10, 12, 13, 18-23). MemTotal (kB, test_metrics_data)
-- is the ground truth; shared_buffers / effective_cache_size are not
-- (effective_cache_size stayed 16GB on 64GB runs).
--
-- Tiers: < 20 GiB visible -> 16, < 40 -> 32, < 70 -> 64; anything larger is
-- the 128GB chassis and keeps 124 (later kernels report 123.x GiB).
-- Tests with no MemTotal sample are left alone. Only `tests` is
-- updated: farm nodes have no submission table, and the analysis copy is
-- rebuilt from tests.

BEGIN;

CREATE TEMP TABLE siren_mem ON COMMIT DROP AS
SELECT
  test,
  CASE
    WHEN gib < 20 THEN 16
    WHEN gib < 40 THEN 32
    WHEN gib < 70 THEN 64
    ELSE 124
  END AS mem_gb
FROM (
  SELECT test, min(value) / 1024 / 1024 AS gib
  FROM test_metrics_data
  WHERE server = 'siren' AND metric = 'MemTotal'
  GROUP BY test
) m;

UPDATE tests t
SET server_mem_gb = m.mem_gb
FROM siren_mem m
WHERE t.server = 'siren'
  AND t.test = m.test
  AND t.server_mem_gb IS DISTINCT FROM m.mem_gb;

COMMIT;

-- Sanity
SELECT server_mem_gb, count(*) AS tests, min(test), max(test)
FROM tests
WHERE server = 'siren'
GROUP BY 1
ORDER BY 1;
