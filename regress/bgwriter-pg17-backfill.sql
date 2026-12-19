-- PG17+ test_bgwriter rows collected before the benchwarmer pg_stat_io fix
-- have buffers_alloc stored in buffers_backend (the query listed alloc
-- before the literal 0 backend column; the parser reads them the other way).
-- Move the value back and zero backend writes, which were never collected.
-- Safe to re-run: only touches PG17+ rows that still have buffers_alloc = 0.
--
--   psql -d results -f regress/bgwriter-pg17-backfill.sql

BEGIN;

UPDATE test_bgwriter b
SET buffers_alloc = b.buffers_backend,
    buffers_backend = 0
FROM tests t
WHERE t.server = b.server
  AND t.test = b.test
  AND substring(t.server_version FROM 'PostgreSQL ([0-9]+)')::int >= 17
  AND b.buffers_alloc = 0
  AND b.buffers_backend > 0;

COMMIT;
