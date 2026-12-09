\set SIZEGB :scale
DROP TABLE IF EXISTS cbc_data;
CREATE TABLE cbc_data AS SELECT gs.x AS seq,pgs.*
  FROM generate_series(0, :SIZEGB * 12500,1) gs(x)
  LEFT JOIN pg_settings pgs ON (true);
