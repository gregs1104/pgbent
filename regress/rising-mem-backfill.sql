-- Backfill rising tests.server_mem_gb from the per-test MemTotal sample.
-- The rising archive predates the column, so every test came back NULL.
-- Re-apply after any rising archive re-import, with rising-cpu-backfill.sql.
--
-- Eras seen in MemTotal: 64GB through the 3950X years (to test 1895), the
-- 128GB chassis after (125.7 GiB visible -> 125, matching server.server_mem_gb),
-- and an 8GB cap for set 98 "SELECT 5950X 8G CRL" (7.2 GiB visible).
-- Tiers: < 10 GiB -> 8, < 20 -> 16, < 40 -> 32, < 70 -> 64, else 125.
-- Tests with no MemTotal sample stay NULL. Set 86 (two-server) is special:
-- MemTotal there is rising as the client, but Postgres ran on the R7 7700X
-- box, which became siren (64GB, 62 GiB visible in siren's first tests eight
-- days later, set names "7700X 64GB"). Test 8457 is set to 64 by hand.
-- Only `tests` is updated: farm nodes have no submission table, and the
-- analysis copy is rebuilt from tests.

BEGIN;

CREATE TEMP TABLE rising_mem ON COMMIT DROP AS
SELECT
  test,
  CASE
    WHEN gib < 10 THEN 8
    WHEN gib < 20 THEN 16
    WHEN gib < 40 THEN 32
    WHEN gib < 70 THEN 64
    ELSE 125
  END AS mem_gb
FROM (
  SELECT test, min(value) / 1024 / 1024 AS gib
  FROM test_metrics_data
  WHERE server = 'rising' AND metric = 'MemTotal'
    AND test NOT IN (SELECT test FROM tests WHERE server = 'rising' AND set = 86)
  GROUP BY test
) m
UNION ALL
SELECT test, 64 FROM tests WHERE server = 'rising' AND set = 86;

UPDATE tests t
SET server_mem_gb = m.mem_gb
FROM rising_mem m
WHERE t.server = 'rising'
  AND t.test = m.test
  AND t.server_mem_gb IS DISTINCT FROM m.mem_gb;

COMMIT;

-- Sanity
SELECT server_mem_gb, count(*) AS tests, min(test), max(test)
FROM tests
WHERE server = 'rising'
GROUP BY 1
ORDER BY 1;
