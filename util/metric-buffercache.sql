-- shared_buffers state every 10 seconds (PG16+, pg_buffercache installed in
-- the test database). A full buffer header scan is too heavy for the 1 second
-- metric-query.sql loop, and running it separately means a missing extension
-- loses only these rows. Same output format as metric-query.sql.

SELECT /* pgbent-collector */ ' ', v.value, v.metric FROM pg_buffercache_summary() s,
  LATERAL (VALUES
    (s.buffers_used::numeric, 'pg_buffers_used'),
    (s.buffers_dirty, 'pg_buffers_dirty'),
    (s.buffers_pinned, 'pg_buffers_pinned'),
    (round(s.usagecount_avg::numeric, 3), 'pg_buffers_usage_avg')) v(value, metric)
UNION ALL
-- Buffers and dirty buffers at each usage count, the clock sweep picture
-- the average flattens (count 0 is next to be evicted).
SELECT /* pgbent-collector */ ' ', v.value, v.metric FROM pg_buffercache_usage_counts() u,
  LATERAL (VALUES
    (u.buffers::numeric, 'pg_buffers_uc' || u.usage_count),
    (u.dirty, 'pg_buffers_dirty_uc' || u.usage_count)) v(value, metric);

\watch 10
