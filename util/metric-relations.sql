-- Tables, indexes, and TOAST together, every 10 seconds, cumulative since
-- benchwarmer's pg_stat_reset(): scans, buffer hits, and buffer misses (blocks
-- read from the OS or disk). benchwarmer imports psql-relations.log into
-- test_statio_data.
--
-- Hundreds of relations would make every collection a large dump, so the
-- tracked set is the top 50 by blocks fetched plus anything already tracked,
-- until it goes 60 collections (10 minutes) without moving. Only relations
-- whose counters moved, or that just entered the set, are written. Each
-- collection adds a database total row (relid 0, relkind 'd') from
-- pg_stat_database; the difference from the tracked rows is everything else,
-- including the system catalogs (oid below 16384, with their indexes and
-- TOAST), which are left out so the collectors' own catalog lookups don't
-- fill the set, as are the collectors' own pgbent_* temp tables.
--
-- est_blocks is pg_class.relpages, free but only as fresh as the last VACUUM
-- or ANALYZE. size_bytes, pg_relation_size(), is measured when a relation
-- enters the set and every 6th collection (each minute), NULL otherwise.
\set QUIET on
CREATE TEMP TABLE /* pgbent-collector */ pgbent_rel_prev (relid oid, scans bigint, fetched bigint, hit bigint, idle int);
CREATE TEMP TABLE /* pgbent-collector */ pgbent_rel_tick (n int);
INSERT /* pgbent-collector */ INTO pgbent_rel_tick VALUES (0);
\set QUIET off

WITH tick AS (UPDATE pgbent_rel_tick SET n = n + 1 RETURNING n),
cur AS (
  SELECT /* pgbent-collector */ c.oid AS relid, c.relnamespace, c.relname, c.relkind, c.relpages,
    pg_stat_get_numscans(c.oid) AS scans,
    pg_stat_get_blocks_fetched(c.oid) AS fetched,
    pg_stat_get_blocks_hit(c.oid) AS hit,
    row_number() OVER (ORDER BY pg_stat_get_blocks_fetched(c.oid) DESC) AS rn
  FROM pg_class c
  WHERE c.relkind IN ('r', 'p', 'm', 't', 'i', 'I')
    AND c.oid >= 16384
    AND c.relname NOT LIKE 'pgbent\_%'
    AND pg_stat_get_blocks_fetched(c.oid) > 0),
kept AS (
  SELECT c.*, p.relid IS NULL AS entered,
    (p.relid IS NULL OR p.scans <> c.scans OR p.fetched <> c.fetched OR p.hit <> c.hit) AS moved,
    coalesce(p.idle, 0) AS idle
  FROM cur c LEFT JOIN pgbent_rel_prev p USING (relid)
  WHERE c.rn <= 50 OR (p.relid IS NOT NULL AND p.idle < 60)),
del AS (DELETE FROM pgbent_rel_prev),
ins AS (INSERT INTO pgbent_rel_prev
  SELECT relid, scans, fetched, hit, CASE WHEN moved THEN 0 ELSE idle + 1 END FROM kept)
SELECT ' ', k.relid, n.nspname, k.relname, k.relkind,
  CASE WHEN k.relkind IN ('i', 'I') THEN coalesce(tow.relname, t.relname)
    WHEN k.relkind = 't' THEN o.relname ELSE k.relname END,
  k.scans, k.hit, k.fetched - k.hit, k.relpages,
  CASE WHEN k.entered OR tick.n % 6 = 1 THEN pg_relation_size(k.relid) END
FROM kept k CROSS JOIN tick
JOIN pg_namespace n ON n.oid = k.relnamespace
LEFT JOIN pg_index i ON i.indexrelid = k.relid
LEFT JOIN pg_class t ON t.oid = i.indrelid
LEFT JOIN pg_class tow ON tow.reltoastrelid = t.oid
LEFT JOIN pg_class o ON o.reltoastrelid = k.relid
WHERE k.moved OR k.entered OR tick.n % 6 = 1
UNION ALL
SELECT ' ', 0, '', current_database(), 'd', '', NULL, blks_hit, blks_read, NULL, NULL
FROM pg_stat_database WHERE datname = current_database();

\watch 10
