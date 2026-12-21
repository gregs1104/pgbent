---
layout: home
title: Postgres internals collection
permalink: /plans/internals-collection/
parent: Development plans
nav_order: 9
---

# Postgres internals collection

Which Postgres statistics each collector captures, by server version. Goal: finish the I/O accounting work (Postgres counters vs measured disk, `reports/io-accounting.sql`) on fresh runs, starting with the twilight platform rerun (OSM, four-face SELECT, ClickBench, CBC), and give the three-queue plots (`shared_buffers` → OS dirty memory → drive) their first queue.

Nothing here is collected until it is also plotted; the bottleneck is the graphing side, not capture.

**Version floor: PG15.** That is as far back as the farm can test. If the 15 tier happens to run on 14, fine; it is not a design goal. `pg_stat_wal` (PG14+) is therefore always available.

## Current state

- **End of test:** `test_bgwriter` (`get_bgwriter` in `benchwarmer`, already branched at 16 / 17 / 18), `test_stat_database`, `test_statio`, `test_statements`, `test_buffercache` (`pg_buffercache` snapshot; `avg_usage` reaches `submission`).
- **During the run:** `util/metric-query.sql` via `timed-os-stats`, `\watch 5`: client counts by state, max query runtime, `pg_database_size`.
- **Server settings:** `conf/18`, `conf/19` set `track_io_timing` and `log_checkpoints`.
- **Not collected:** `pg_stat_wal`, the full `pg_stat_io` breakdown, wait events, progress views, any per-second internal counter.

## Version changes that matter

| Version | Change |
|---|---|
| 15 (floor) | `pg_stat_bgwriter` holds checkpoint and backend writes. `pg_stat_wal`: `wal_records`, `wal_fpi`, `wal_bytes`, `wal_buffers_full`, `wal_write`, `wal_sync` (+ times with `track_wal_io_timing`). No `pg_stat_io`, no `pg_buffercache_summary()` |
| 16 | `pg_stat_io` added (backend type × object × context; reads, writes, extends, hits, evictions, reuses, fsyncs; op counts). `pg_buffercache_summary()` added |
| 17 | Checkpointer columns leave `pg_stat_bgwriter` for `pg_stat_checkpointer` (`num_timed`, `num_requested`, `buffers_written`, restartpoints, write/sync time). `buffers_backend` / `buffers_backend_fsync` removed (rebuild from `pg_stat_io`) |
| 18 | `pg_stat_io` gets `read_bytes` / `write_bytes` / `extend_bytes` (multi-block I/O counted as one op, so divide bytes, as `get_bgwriter` does) and WAL rows (`object = 'wal'`). `pg_stat_wal` loses `wal_write` / `wal_sync` and their times (now in `pg_stat_io`). `pg_stat_checkpointer` adds `num_done`, `slru_written` |
| 19 | Assume the 18 layout until checked against the release |

Wait events (`pg_stat_activity.wait_event_type` / `wait_event`) exist in every version the farm runs; event names change between majors, so store them raw.

## Collector matrix

| Collector | 15 | 16 | 17 | 18+ |
|---|---|---|---|---|
| End: `test_bgwriter` (exists) | `pg_stat_bgwriter` | `pg_stat_bgwriter` + extends | checkpointer + `pg_stat_io` op counts | checkpointer + `pg_stat_io` bytes |
| End: full `pg_stat_io` rows (new table) | — | op counts | op counts | bytes + WAL rows |
| End: `pg_stat_wal` (new table) | full | full | full | records / FPI / bytes / buffers_full only |
| Per-second: checkpoint writes | `buffers_checkpoint` | `buffers_checkpoint` | `pg_stat_checkpointer.buffers_written` | same as 17 |
| Per-second: relation writes / extends | `buffers_backend` only | `pg_stat_io` ops | `pg_stat_io` ops | `pg_stat_io` bytes |
| Per-second: WAL bytes / fsyncs | `pg_stat_wal` | `pg_stat_wal` | `pg_stat_wal` | `pg_stat_wal` bytes + `pg_stat_io` WAL fsyncs |
| Per-second: wait event counts | yes | yes | yes | yes |
| Every 10 s: `buffers_dirty`, `usagecount_avg` | — | `pg_buffercache_summary()` | same | same |
| Progress views (CBC stages) | yes | yes | yes | yes |

## Files

Per-second SQL can't reference a view or function that doesn't exist in that version — it fails at parse time even inside an untaken `CASE` — so each tier is its own file, picked by `SERVER_VERSION` where `benchwarmer` starts `timed-os-stats` (line ~504):

| File | Versions |
|---|---|
| `util/metric-query-15.sql` | 15 (current content + `pg_stat_bgwriter` checkpoint / backend writes, `pg_stat_wal`, wait events) |
| `util/metric-query-16.sql` | 16 |
| `util/metric-query-17.sql` | 17 |
| `util/metric-query.sql` | 18+ (newest stays the default name) |

All tiers move from `\watch 5` to `\watch 1`. The buffercache rows are a separate collector, `util/metric-buffercache.sql` (`\watch 10`, into `psql-buffercache.log`), started only on 16+ when `pg_buffercache` is installed in the test database. A query error ends `\watch`, so folding it into the main loop with a `CASE` gate would lose every per-second metric on a database without the extension.

Counters are emitted as raw cumulative values (simple SQL, same shape in every tier). `benchwarmer` runs `pg_stat_reset_shared` for `wal`, `bgwriter`, `io` (16+), and `checkpointer` (17+) before each test so they start near zero. Hosted servers may refuse the resets (superuser or a grant), so nothing depends on them: `test_bgwriter`, `test_stat_io`, and `test_stat_wal` are all end minus start snapshot (`util/stat-delta.sql` for the latter two), and viewers difference the per-second counters. Counter rows have `style = 'counter'` in `metrics_info`. On 18+, `pg_wal_written_bytes` (pg_stat_io WAL `write_bytes`) over `pg_wal_bytes` measures WAL page rewrites directly. Turning them into per-second rates — and the buffercache samples into fill / drain curves — is post-test delta analysis, which belongs in the viewer: the natural next step for `metview.py` and the `reports/*.py` plots, see [metview.md](metview.md).

New end-of-test tables go in `prequel.sql` and `init/resultdb.sql`; new metric names get `metrics_info` rows.

## Order

1. Full `pg_stat_io` and `pg_stat_wal` snapshots (direct WAL rewrite / FPI measurement; per-context splits for CTAS / VACUUM / scans).
2. Per-second checkpoint writes, relation writes / extends, WAL bytes / fsyncs (settles "was a checkpoint running" on traces like rising 8160 / 8204).
3. Per-second wait event counts.
4. 10 s `buffers_dirty` / `usagecount_avg` (first-queue plots, cache warm-up curve).
5. Progress views for CBC phases.

Twilight rerun target: 1–3 at minimum, on 18 and 19.

Status (2026-12-21): 1–4 implemented; court (16, 18) is the scaffolding host, then twilight full-system test, then siren acceptance. The 15 and 17 tiers are untested until a farm host runs those versions.
