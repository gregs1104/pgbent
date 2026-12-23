-- Backfill: remove tests whose recorded run time is a mistake.
--
-- Bad rows (found 2026-12-23 when totalling runtime across the results DB):
--   * start_time or end_time missing, or end_time <= start_time
--     (siren 2819, 3516, 3635; rising 6812 -- aborted/unfinished runs)
--   * absurd durations from a bad end_time stamp
--     (decade 1521: 233 days; rising 7554: 5.8 days -- select-pages, 2022-07)
--
-- Re-apply after any archive re-import of those servers. Idempotent: matches
-- the explicit keys below, plus any untimed/negative row, so it is safe to
-- run on any results database. Deletes dependents first (not every table has
-- a foreign key), then the tests row.

BEGIN;

CREATE TEMP TABLE bad_tests ON COMMIT DROP AS
SELECT server, test FROM tests
 WHERE start_time IS NULL OR end_time IS NULL OR end_time <= start_time
UNION
SELECT * FROM (VALUES ('decade', 1521), ('rising', 7554)) AS v(server, test);
-- Without stats the planner can sort all of test_metrics_data to disk.
ANALYZE bad_tests;

DELETE FROM submission_metric_rollups d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM submission d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_bgwriter d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_buffercache d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_metrics_data d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_settings d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_stat_database d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_stat_io d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_stat_wal d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_statements d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_statements_data d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_statio d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM test_statio_data d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM timing d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;
DELETE FROM tests d USING bad_tests b WHERE d.server = b.server AND d.test = b.test;

COMMIT;
