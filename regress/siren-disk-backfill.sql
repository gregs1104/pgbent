-- Siren tests.server_disk corrections from per-test mount + I/O evidence
-- (pg_settings.txt mount tables, iostat totals; checked 2026-12-20).
--
-- The original siren server_disk backfill stamped SK41 2TB on sets 1-33.
-- Sets 4-7 (2023-01-22 .. 2023-02-14) ran the database on /fire4tb, the
-- FireCuda 530 4TB, which then left siren (likely for twilight) and came back
-- for sets 49-57. Sets 1-3 and 8-33 are SK41; set 34 is the Crucial T705;
-- both already correct.
--
--   psql -d results -f regress/siren-disk-backfill.sql

BEGIN;

UPDATE tests SET server_disk = 'FireCuda 530 4TB'
WHERE server = 'siren' AND set BETWEEN 4 AND 7;

UPDATE submission s SET disk = t.server_disk
FROM tests t
WHERE s.server = 'siren' AND t.server = s.server AND t.test = s.test
  AND t.set BETWEEN 4 AND 7;

COMMIT;

SELECT set, server_disk, count(*) AS tests
FROM tests WHERE server = 'siren' AND set BETWEEN 1 AND 35
GROUP BY 1, 2 ORDER BY 1;
