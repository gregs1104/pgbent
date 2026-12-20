-- Twilight tests.server_disk corrections from per-test mount + I/O evidence
-- (pg_settings.txt mount tables, iostat.log / iostat.csv peaks, set names;
-- audited 2026-12-20).
--
-- Everything through set 110 had been stamped SK41 2TB, and set 111 had the
-- un-normalized label 'Crucial T705'. Actual database drives by era:
--
--   sets   1- 50 (2023-03-02 .. 2023-05-14): FireCuda 530 4TB (/fire4tb;
--                moved from siren after set 7. Sets 1-4 ran all DB I/O on
--                /fire4tb; sets 5-50 kept DB on /fire4tb with the OSM
--                flat-nodes file on /rocket).
--   sets  51- 52 (2023-05-16 .. 2023-05-18): Sabrent Rocket 4 Plus 2TB
--                (/fire4tb removed; set 51 'OSM 128GB Rocket DB+Nodes').
--   sets  53- 75 (2023-06-05 .. 2024-04-30): scale-100 in-RAM SELECT. /sk41
--                was mounted as the chassis bench drive (left as SK41 2TB
--                here), though apt PGDATA lived on / and /sk41 had 0 I/O.
--   sets  76- 98 (2024-05-01 .. 2024-08-10): Crucial T705 2TB (/crucial;
--                9.2 GB/s OSM write, 10.6 GB/s Range Scan read).
--   sets 100-104 (2024-08-27 .. 2025-03-21): SK41 2TB (/sk41; set 103 was
--                client-only against siren, also SK41 2TB). Already right.
--   set  105     (2025-03-22):               Crucial T705 2TB (swapped into
--                the /fire mountpoint when FireCuda moved to siren).
--   set  106     (2025-03-28 .. 2025-04-02): SK41 2TB (/sk41). Already right.
--   sets 107-111 (2025-07-05 .. 2025-09-22): Crucial T705 2TB (/sk41 gone;
--                set names still say SK41 by habit, as set 113 also does,
--                but /fire sustains 7.7-8.0 GB/s writes — PCIe 5.0 T705,
--                matching set 111's 'Crucial T705' stamp).
--   sets 113+    (2025-10-15+):              Fury G5 4TB (/fury0, /fury1),
--                except set 114 client-only against abbey (Apple AP2048Z).
--                Fixes one blank server_disk row (test 2716 in set 124).
--
--   psql -d results -f regress/twilight-disk-backfill.sql

BEGIN;

UPDATE tests SET server_disk = 'FireCuda 530 4TB'
WHERE server = 'twilight' AND set BETWEEN 1 AND 50;

UPDATE tests SET server_disk = 'Sabrent Rocket 4 Plus 2TB'
WHERE server = 'twilight' AND set BETWEEN 51 AND 52;

UPDATE tests SET server_disk = 'Crucial T705 2TB'
WHERE server = 'twilight'
  AND (set BETWEEN 76 AND 98 OR set = 105 OR set BETWEEN 107 AND 111);

UPDATE tests SET server_disk = 'Fury G5 4TB'
WHERE server = 'twilight' AND set >= 113 AND set <> 114
  AND coalesce(server_disk, '') = '';

UPDATE submission s SET disk = t.server_disk
FROM tests t
WHERE s.server = 'twilight' AND t.server = s.server AND t.test = s.test
  AND s.disk IS DISTINCT FROM t.server_disk;

COMMIT;

SELECT server_disk, count(*) AS tests, min(set) AS first_set, max(set) AS last_set,
  min(end_time)::date AS first_dt, max(end_time)::date AS last_dt
FROM tests WHERE server = 'twilight'
GROUP BY 1 ORDER BY 5;
