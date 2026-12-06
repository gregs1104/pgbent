-- Locale microbench: COUNT(DISTINCT) under the database default collation.
-- Init: SCRIPT=collate-init BENCHBIN=…/util/collate-bench ./benchwarmer 1
-- Pair with collate-distinct-c (COLLATE "C") on the same table.
SELECT COUNT(DISTINCT phrase) FROM collate_phrases;
