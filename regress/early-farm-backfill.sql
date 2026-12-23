-- Backfill the reloaded early farm hosts (2020-2024 history):
--   crystal  M1 MacBook Pro 13" (MacBookPro17,1), 8GB, the launch-week M1
--   pony     Intel NUC10i5FNB, i5-10210U
--   stitch   2015 MacBook Pro (MacBookPro11,4), i7-4770HQ, 16GB
--   fragile  2019 16" MacBook Pro (MacBookPro16,1), i9-9980HK, 64GB
--   breathe  2022 MacBook Air (Mac14,2), Apple M2, 16GB, 512GB
-- Re-apply after any re-import of these archives, then run
-- bad-duration-backfill.sql. Only blank fields are filled, except
-- server_cpu, which is normalized to the farm's short labels.
--
-- pony disks come from set names: 7-9 "MX500 SATA", 10-19 "Phison E12 QLC",
-- 22+ "SK 2TB" (server row: SK31 Gold 2TB). Sets 20-21 ("64GB TLC" and an
-- unnamed OSM set) don't name the drive and stay blank. pony memory is
-- already stamped (15 = 16GB, 62 = 64GB from set 20 on).
-- fragile's OSM sets 9 and 10 name only "Crucial SSD" and "Intel SSD";
-- its other sets ran on the internal drive.
-- OS comes from the version string: darwin19 = macOS 10.15, darwin20 =
-- macOS 11, darwin21 = macOS 12 (breathe: 14.4 on darwin21.5.0); Ubuntu release from the package suffix (15.2-1 has none).

BEGIN;

UPDATE tests SET server_cpu = CASE server
    WHEN 'crystal' THEN 'Apple M1'
    WHEN 'pony' THEN 'i5-10210U'
    WHEN 'stitch' THEN 'i7-4770HQ'
    WHEN 'fragile' THEN 'i9-9980HK'
    WHEN 'breathe' THEN 'Apple M2' END
WHERE server IN ('crystal', 'pony', 'stitch', 'fragile', 'breathe');

UPDATE tests SET server_mem_gb = CASE server WHEN 'crystal' THEN 8 WHEN 'stitch' THEN 16 WHEN 'fragile' THEN 64 WHEN 'breathe' THEN 16 END
WHERE server IN ('crystal', 'stitch', 'fragile', 'breathe') AND server_mem_gb IS NULL;

UPDATE tests SET server_disk = CASE
    WHEN server = 'crystal' THEN 'APPLE SSD AP0256Q'
    WHEN server = 'stitch' THEN 'APPLE SSD SM0256G'
    WHEN server = 'breathe' THEN 'APPLE SSD AP0512Z'
    WHEN server = 'fragile' AND set = 9 THEN 'Crucial SSD'
    WHEN server = 'fragile' AND set = 10 THEN 'Intel SSD'
    WHEN server = 'fragile' THEN 'APPLE SSD AP1024N'
    WHEN server = 'pony' AND set BETWEEN 7 AND 9 THEN 'Crucial MX500 SATA'
    WHEN server = 'pony' AND set BETWEEN 10 AND 19 THEN 'Phison E12 QLC'
    WHEN server = 'pony' AND set >= 22 THEN 'SK31 Gold 2TB' END
WHERE server IN ('crystal', 'pony', 'stitch', 'fragile', 'breathe') AND coalesce(server_disk, '') = '';

UPDATE tests SET server_os_release = CASE
    WHEN server_version ~ 'darwin19' THEN 'macOS 10.15 Darwin ' || substring(server_version FROM 'darwin([0-9.]+)')
    WHEN server_version ~ 'darwin20' THEN 'macOS 11 Darwin ' || substring(server_version FROM 'darwin([0-9.]+)')
    WHEN server_version ~ 'darwin21' THEN 'macOS 12 Darwin ' || substring(server_version FROM 'darwin([0-9.]+)')
    WHEN server_version ~ '(ubuntu0\.|pgdg)[0-9]{2}\.[0-9]{2}'
      THEN 'Ubuntu ' || substring(server_version FROM '(?:ubuntu0\.|pgdg)([0-9]{2}\.[0-9]{2})') END
WHERE server IN ('crystal', 'pony', 'stitch', 'fragile', 'breathe') AND coalesce(server_os_release, '') = '';

UPDATE tests SET script = 'osm2pgsql-1.8' WHERE server = 'pony' AND script = 'osm2pgsl-1.8';

UPDATE server SET server_cpu = CASE server
    WHEN 'crystal' THEN 'Apple M1'
    WHEN 'pony' THEN 'i5-10210U'
    WHEN 'stitch' THEN 'i7-4770HQ'
    WHEN 'fragile' THEN 'i9-9980HK'
    WHEN 'breathe' THEN 'Apple M2' END
WHERE server IN ('crystal', 'pony', 'stitch', 'fragile', 'breathe');

COMMIT;
