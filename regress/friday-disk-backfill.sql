-- Friday (M4 Max MBP, retired) disk corrections, for any re-load of its archive.
-- Re-apply after importing friday data, then check with
--   python3 regress/disk-check.py --server friday
--
-- Every OSM set ran on the internal Apple AP2048Z except set 2 ("OSM SK41",
-- tests 32-33, 2025-06-06..07): an external SK41 2TB over TB5, one of the
-- pair later striped on abbey.
--
-- Set 2 db_disks: the external drive's iostat was never captured. disk0 moved
-- ~0.8 TB per load there vs ~14 TB on the internal-drive loads, and the extra
-- captured devices (disk4/disk5) were idle or small, so disk0 would report
-- the wrong drive. 'none' makes write_internals leave disk MB/s NULL.
--
--   psql -d results -f regress/friday-disk-backfill.sql

BEGIN;

UPDATE tests SET server_disk = 'Apple AP2048Z', db_disks = 'disk0'
WHERE server = 'friday' AND set <> 2;

UPDATE tests SET server_disk = 'SK41 2TB', db_disks = 'none'
WHERE server = 'friday' AND set = 2;

UPDATE server SET server_disk = 'Apple AP2048Z'
WHERE server = 'friday';

COMMIT;

SELECT set, server_disk, db_disks, count(*) AS tests
FROM tests WHERE server = 'friday'
GROUP BY 1, 2, 3 ORDER BY 1;
