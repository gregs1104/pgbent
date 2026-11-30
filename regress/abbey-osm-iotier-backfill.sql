-- Classify Abbey OSM runs by Darwin I/O throttle tier in tests.multi.
-- Convention (osm2pgsql% only): 0 = pg_ctl / tier 0 unclamped; 1 = brew services / tier 1.
-- Legacy MULTI=5 was the old index bit-shift override.

-- Known unclamped (pg_ctl / tier 0) — from testset.info
UPDATE tests SET multi = 0
WHERE server = 'abbey'
  AND script LIKE 'osm2pgsql%'
  AND set IN (14, 15, 16, 21, 27, 29);

-- Everything else on abbey OSM was brew services (tier 1), including older sets
UPDATE tests SET multi = 1
WHERE server = 'abbey'
  AND script LIKE 'osm2pgsql%'
  AND multi IS DISTINCT FROM 0;
