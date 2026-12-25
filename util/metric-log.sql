-- New jsonlog events since the last collection, one JSON object per line.
-- Reads the server's own log over SQL (pg_read_binary_file), so it works the
-- same on a farm host and a production server with no file access. Starts at
-- the end of the current jsonlog file, so only events from now on are read.
-- benchwarmer imports psql-log.log into test_log_data.
--
-- Needs jsonlog in log_destination (logging_collector = on). Without it
-- pg_current_logfile('jsonlog') is NULL and nothing is emitted.
-- pg_current_logfile and pg_ls_logdir come with pg_monitor; pg_read_binary_file
-- needs superuser or GRANT EXECUTE ON FUNCTION pg_read_binary_file(text, bigint, bigint, boolean).
--
-- Reads bytes and cuts at the last newline, since a read can end inside a
-- multibyte character; the partial line is read again next time. A line
-- longer than the read size doubles it until the line fits. After rotation
-- the old file is read to its end, then the next file by modification time
-- and name, so files from rotations between collections aren't skipped. A
-- file shorter than the saved position was truncated and is read from 0. Events from
-- statements marked "-collector */" (pgbent's own collectors) are left out.
\set QUIET on
CREATE TEMP TABLE /* pgbent-collector */ pgbent_log_pos (file text, pos bigint, chunk integer, notnl bytea);
INSERT /* pgbent-collector */ INTO pgbent_log_pos
  SELECT f, coalesce((SELECT size FROM pg_ls_logdir() WHERE name = regexp_replace(f, '^.*/', '')), 0),
    8388608,
    (SELECT decode(string_agg(lpad(to_hex(i), 2, '0'), ''), 'hex') FROM generate_series(0, 255) i WHERE i <> 10)
  FROM pg_current_logfile('jsonlog') f;
\set QUIET off

WITH /* pgbent-collector */ dir AS (
  SELECT name, size, modification FROM pg_ls_logdir() WHERE name LIKE '%.json'),
st AS (
  SELECT p.file, p.chunk, p.notnl, d.modification,
    CASE WHEN d.size < p.pos THEN 0 ELSE p.pos END AS pos,
    pg_current_logfile('jsonlog') AS cur
  FROM pgbent_log_pos p LEFT JOIN dir d ON d.name = regexp_replace(p.file, '^.*/', '')),
rd AS (
  SELECT st.*, coalesce(pg_read_binary_file(file, pos, chunk, true), ''::bytea) AS raw,
    coalesce(regexp_replace(file, '[^/]*$', '') ||
      (SELECT d.name FROM dir d
       WHERE (d.modification, d.name) > (st.modification, regexp_replace(st.file, '^.*/', ''))
       ORDER BY d.modification, d.name LIMIT 1),
      CASE WHEN st.cur IS DISTINCT FROM st.file THEN st.cur END) AS next
  FROM st),
cut AS (
  SELECT rd.*, rtrim(raw, notnl) AS keep,
    length(raw) < chunk AND length(rtrim(raw, notnl)) = 0 AND next IS NOT NULL AS advance
  FROM rd),
upd AS (
  UPDATE pgbent_log_pos p SET
    file = CASE WHEN c.advance THEN c.next ELSE p.file END,
    pos = CASE WHEN c.advance THEN 0 ELSE c.pos + length(c.keep) END,
    chunk = CASE WHEN length(c.keep) = 0 AND length(c.raw) = c.chunk THEN c.chunk * 2 ELSE 8388608 END
  FROM cut c)
SELECT line
FROM cut, regexp_split_to_table(convert_from(cut.keep, current_setting('server_encoding')), E'\n') AS line
WHERE line <> '' AND line NOT LIKE '%-collector */%';

\watch 1
