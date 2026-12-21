-- tests.db_disks for runs recorded before benchwarmer stamped it.
-- write_internals falls back to each test's busiest device when db_disks is
-- NULL; that is right for single-disk databases but counts only one leg of
-- a stripe. List multi-device database volumes here. Hosts whose drive history
-- is known (rising, siren, twilight) are then relabeled per test from
-- pg_settings.txt mounts by regress/db-disks-from-mounts.py, which is more
-- reliable than busiest-device for runs that barely touch disk.
--
-- Needs the tests.db_disks column from the prequel.sql 2026-12-20 block.
--
--   psql -d results -f regress/db-disks-backfill.sql

-- Known multi-device database volumes. Explicit, so they override the
-- busiest-device guess below even if it already ran.
-- Abbey dual-TB5 SK41 APFS RAID0 tablespace stripe (CBC sets 40/41).
-- Set 40 lost disk7 to the old iostat -n truncation; listing it is harmless.
UPDATE tests SET db_disks = 'disk5 disk7'
WHERE server = 'abbey' AND set IN (40, 41);
-- Same sets: server_disk names the stripe, not the internal drive.
UPDATE tests SET server_disk = 'SK41x2 TB5 RAID0'
WHERE server = 'abbey' AND set IN (40, 41);
-- Siren CTAStorm: one-off test with pg_wal moved onto the OSM disk (SK41 data,
-- FireCuda 4TB WAL, ~2.57 TB each); it did not speed anything up. WAL counts
-- as database I/O, same as get_db_disks (data dir + pg_wal + tablespaces).
UPDATE tests SET db_disks = 'nvme0n1 nvme2n1'
WHERE server = 'siren' AND set = 49;

-- Everything else: the set's busiest device by total MB moved. Per set, not
-- per test: fully cached tests (indexed selects) are busier on the log disk
-- than the idle database disk. OSM flat-nodes / planet disks run 30-40% of
-- the database disk on siren/twilight and correctly lose. In-RAM SELECT /
-- ClickBench sets move a few GB total, so the pick there is a coin toss but
-- their disk numbers are ~0 either way. One full scan of test_metrics_data
-- (~11 min locally).
UPDATE tests t SET db_disks = b.dev
FROM (
  SELECT DISTINCT ON (t.server, t.set) t.server, t.set,
    split_part(d.metric, '_', 1) AS dev
  FROM tests t JOIN test_metrics_data d USING (server, test)
  WHERE d.metric ~ '^disk[0-9]+_MB/s$' OR d.metric ~ '_[rw]MB/s$'
  GROUP BY t.server, t.set, 3
  ORDER BY t.server, t.set, sum(d.value) DESC
) b
WHERE t.server = b.server AND t.set = b.set AND t.db_disks IS NULL;
