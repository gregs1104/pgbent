\set SIZEGB :scale
DROP TABLE IF EXISTS cbc_data;
SELECT name,current_setting(name) FROM pg_settings where name in ('autovacuum','shared_buffers');
SELECT pg_stat_reset();
SELECT pg_stat_statements_reset();
\timing on
\set ECHO queries
CREATE TABLE cbc_data AS SELECT gs.x AS seq,pgs.* FROM generate_series(0, :SIZEGB * 12500,1) gs(x) LEFT JOIN pg_settings pgs ON (true);
VACUUM (FREEZE ON, ANALYZE ON, VERBOSE ON) cbc_data;
EXPLAIN (ANALYZE ON, BUFFERS ON) SELECT max(sourceline) FROM cbc_data WHERE name='shared_buffers';
EXPLAIN (ANALYZE ON, BUFFERS ON) SELECT max(sourceline) FROM cbc_data WHERE name='shared_buffers';
EXPLAIN (ANALYZE ON, BUFFERS ON) SELECT max(sourceline) FROM cbc_data WHERE seq < :SIZEGB * 6250 LIMIT :SIZEGB * 125;
CREATE INDEX by_name ON cbc_data (name);
CLUSTER verbose cbc_data USING by_name;
EXPLAIN (ANALYZE ON, BUFFERS ON) SELECT max(sourceline) FROM cbc_data WHERE name='shared_buffers';
EXPLAIN (ANALYZE ON, BUFFERS ON) SELECT max(sourceline) FROM cbc_data WHERE name='shared_buffers';
\timing off
\x on
SELECT pg_relation_size('cbc_data') AS "Size-Table";
SELECT pg_relation_size('by_name') AS "Size-Index";
--SELECT * FROM pg_stat_statements;
