---
layout: home
title: Query Log collection
permalink: /plans/query-log/
parent: Development plans
nav_order: 10
---

# Query Log collection

Collect the server's own log events during each test, the same way the farm collects metrics, so pgtune's **Query Log** panel can play them back beside the statements, waits, and I/O pages. The panel design lives in pgtune (`docs/plans/query-log.md` there); this plan is the collection side: the server settings, the collector, the `test_log_data` table, and the import.

The same collector query is what pgtune runs against a live server, so the design has to work on a production server, not just the farm. That rules out copying text log files around: nothing reads the log except through a database connection.

## Why logs, given the stats views

`pg_stat_statements` keeps aggregates per `queryid` in a fixed number of slots (`pg_stat_statements.max`). When the slots fill, the least-used entries are deallocated, and a one-shot statement (`calls = 1`) is the first to go: if it arrives and is evicted between two samples, no snapshot ever sees it. An entry that is evicted and comes back restarts its counters, so diffs between samples skew. The log sees every qualifying execution as it finishes, with its full text, duration, and `query_id`, and has no capacity to compete for.

What the log adds, by event type:

| Event | Setting | What the stats views can't show |
|-------|---------|----------------------------------|
| Slow statements | `log_min_duration_statement` | individual executions, their time of day, parameters; statements evicted from `pg_stat_statements` |
| Temp files | `log_temp_files` | which execution made each file, and its size (`temp_bytes` is aggregate, and undercounts parallel sorts, see [internals-collection.md](internals-collection.md)) |
| Lock waits | `log_lock_waits` | blocker and victim after the wait has ended; sampled wait events only see waits in progress |
| Checkpoints, autovacuum | `log_checkpoints`, `log_autovacuum_min_duration` | per-event detail at the time it happened |
| Errors | always | statements that fail or are cancelled never reach `pg_stat_statements` |

## The join key: `query_id`

Log events carry `query_id`, the same hash `pg_stat_statements` reports as `queryid` (both come from `compute_query_id`, which loading `pg_stat_statements` turns on). That is what connects a log event to its statement row.

- The log carries the **top-level** statement's id (`pgstat_report_query_id()` keeps the first id it sees until the next top-level statement). With `pg_stat_statements.track = all`, nested statements inside functions get their own rows, but their log events point at the outer call.
- A parallel sort's temp files are deleted, and so logged, by the leader, with the leader's pid and id; the workers log nothing (court CBC, PG18). `leader_pid` appears on events a worker does log.
- Checkpoints, autovacuum, connection events, and errors raised before parse analysis have `query_id` 0.
- So do lock waits on a table lock taken during parse analysis (an `UPDATE` waiting on `LOCK TABLE`): the event has the statement text and, in `detail`, the blocking pid, but no id. Waits during execution (row locks) happen after the id is set.
- VERBOSE output (`VACUUM`, `CLUSTER`) is logged at INFO, with the statement's id, when `log_min_messages = info`.

## Server settings

`jsonlog` (PG15+, the farm floor) writes one JSON object per event per line, with named fields: `timestamp`, `pid`, `session_id`, `line_num`, `dbname`, `user`, `application_name`, `backend_type`, `leader_pid`, `error_severity`, `state_code`, `message`, `detail`, `hint`, `context`, `statement`, `query_id`, and more. That removes the problems with text logs: multi-line entries, events split by `log_line_prefix`, and parsing that depends on locale and prefix.

`logging.conf` stays a general deployable file, including `log_lock_waits = on` and the default `log_min_duration_statement = 5min`. The jsonlog settings are farm-specific and live in every `conf/*/conf.d/farm.conf`. Every farm run collects the log. The workload knob is `zz-log-duration.conf`, which sorts after `logging.conf` and is overwritten for each test set the same way `wl/` scripts rewrite `params`: pgbench SELECT `5min`, CBC and ClickBench `0`, OSM `10ms`. `util/set-log-duration` writes the deployed file and reloads. Homebrew has no `conf.d`; the same helper `ALTER SYSTEM`s the duration into `postgresql.auto.conf`.

```
logging_collector = on            # restart; jsonlog needs it
log_destination = 'stderr,jsonlog'
lc_messages = 'C'                 # message text is parsed for kind and duration
```

`stderr` stays so the human-readable log is still written, but with `logging_collector` on it moves from Debian's `/var/log/postgresql` to the data directory's `log/` (`pg_lsclusters` shows the new location). `compute_query_id = on` is already in every version's `logging.conf`.

## Collector

`util/metric-log.sql`, run by `timed-os-stats` under `\watch 1`, writing `results/$SERVERNAME/$TEST/psql-log.log`. It follows the `util/metric-statements.sql` pattern: a session temp table holds state between collections, and the query carries the `/* pgbent-collector */` marker.

`benchwarmer` and `runset` set `PGAPPNAME=pgbent` on harness and collector connections. The workload is launched with `PGAPPNAME=pgbench`. `jsonlog` records `application_name`, so Query Log can drop the collection without matching each query's text. `pg_stat_statements` has no application name: a collector query id seen on a `pgbent` log event is left out of the statements page too.

Each collection:

1. `pg_current_logfile('jsonlog')` names the active file. On the first collection, start at its current size (from `pg_ls_logdir()`), so only events from the test window are read.
2. `pg_read_binary_file(file, offset, 8MB)` reads the new bytes. Cut at the last newline (`rtrim` with every byte but newline) and carry the partial line to the next read. Bytes, not text: a chunk boundary can fall inside a multibyte character, and the newline byte can't. A line longer than the read doubles the read size until it fits.
3. Once the file is read to its end and a newer file exists, move to the **next** file by modification time and name, not the current one: several rotations between collections would otherwise skip files. A file shorter than the saved offset was truncated on rotation and is read from 0.
4. Convert the complete lines to text and emit one JSON object per line. Advance the offset.

Prototype status (`util/metric-log.sql`): every event collected exactly once, checked by `session_id` and `line_num` against the files, on a local PG17 scratch cluster (7,516 events: five rotations, a 20MB statement, multibyte and multi-line text, an error, a lock wait, temp files) and on court PG18 during a 10GB CBC pass (42 events). 8MB a second is the throughput limit; a burst beyond that lags and catches up, nothing is lost. The read and split cost lands on the server being measured, another reason to keep thresholds above 0 on fast workloads.

Privileges: `pg_current_logfile()` and `pg_ls_logdir()` are granted to `pg_monitor`. `pg_read_binary_file` needs superuser or an explicit `GRANT EXECUTE ON FUNCTION pg_read_binary_file(text, bigint, bigint)`; with the grant, files in `log_directory` are readable, nothing outside it. The farm runs as superuser; the grant is for pgtune on production servers.

If `pg_current_logfile('jsonlog')` returns NULL (no `jsonlog`), or the functions are refused (hosted services), the collector writes nothing and the rest of the test is unaffected.

## Storage and import

```sql
CREATE TABLE test_log_data (
  server     text NOT NULL,
  test       integer NOT NULL,
  logged     timestamptz NOT NULL,   -- event "timestamp"
  pid        integer,
  severity   text,                   -- "error_severity"
  state_code text,
  query_id   bigint,
  backend_type text,
  kind       text,                   -- derived: statement, temp, lock, checkpoint, autovacuum, error, notice, other
  duration_ms float8,                -- derived from "duration: … ms" messages
  event      jsonb NOT NULL          -- the full event
);
```

Field names follow `jsonlog`'s, so a later OpenTelemetry mapping is a rename. The full event stays as `jsonb`, so fields added in later versions need no schema change.

Import in `metrics2csv`, beside `psql-statements.log`: JSON contains `|` and backslashes, so load with `\copy … WITH (FORMAT csv, DELIMITER E'\x01', QUOTE E'\x02')` into a one-column `jsonb` temp table, then `INSERT … SELECT` the derived columns.

`kind` and `duration_ms` come from `message` text, which is stable but not structured, and is translated when `lc_messages` is not English. The farm sets `lc_messages = 'C'` in `farm.conf`; on production servers with another language, `kind` falls back to `state_code` and severity, and `duration_ms` stays NULL.

- `duration: 12.3 ms  statement: …` / `execute <name>: …` → `statement`
- `temporary file: path "…", size N` → `temp`
- `process N still waiting for … after N ms` → `lock`
- `checkpoint starting` / `checkpoint complete` → `checkpoint`
- `automatic vacuum` / `automatic analyze` → `autovacuum`
- severity `ERROR`, `FATAL`, `PANIC` → `error`
- severity `INFO`, `NOTICE`, `WARNING` → `notice` (VERBOSE output lands here)

Temp file events are logged when the file is deleted, at the end of the statement that wrote it (court CBC: eight `CREATE INDEX` temp files written over 8 seconds, all logged at its finish). On the timeline they mark when the statement ended, not when the I/O happened.

## Later

- Per-second counts by `kind` into `test_metrics_data` (registered in `metrics_info`), so log activity graphs on the same timeline as everything else.
- `pg_stat_statements_info.dealloc` as a metric, to show which intervals lost statement entries and need the log to fill them in.

## Farm default

Every farm run collects `jsonlog` from `farm.conf`. Each test set overwrites deployed `zz-log-duration.conf`: pgbench SELECT `5min`, CBC and ClickBench `0`, OSM `10ms`. Court PG18's prototype `conf.d/querylog.conf` goes away once `farm.conf` is deployed.

## Open questions

- **Log location.** The log should not sit on `db_disks`; check where each farm host's `log_directory` lands.
