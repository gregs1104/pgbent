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

- **End of test:** `test_bgwriter` (`get_bgwriter` in `benchwarmer`, backend writes from `pg_stat_io` on 16+), `test_stat_io` (16+, full `backend_type × object × context` delta via `util/stat-delta.sql`), `test_stat_wal` (delta), `test_stat_database`, `test_statio`, `test_statements`, `test_buffercache` (`pg_buffercache` snapshot; `avg_usage` reaches `submission`).
- **During the run:** tiered `util/metric-query*.sql` via `timed-os-stats`, `\watch 1`: client counts by state, max query runtime, `pg_database_size`, checkpoint / bgwriter / backend writes, relation reads and extends, WAL counters, active client wait events, and on 18+ `pg_aios` occupancy plus a handle-count histogram by state and length; plus `util/metric-buffercache.sql` at `\watch 10` (`pg_buffercache_summary()` on 16+).
- **Server settings:** `conf/18`, `conf/19` set `track_io_timing` and `log_checkpoints`.
- **Not yet collected:** progress views (`pg_stat_progress_*`), non-client-backend wait events (parallel / I/O workers).

## Version changes that matter

| Version | Change |
|---|---|
| 15 (floor) | `pg_stat_bgwriter` holds checkpoint and backend writes. `pg_stat_wal`: `wal_records`, `wal_fpi`, `wal_bytes`, `wal_buffers_full`, `wal_write`, `wal_sync` (+ times with `track_wal_io_timing`). No `pg_stat_io`, no `pg_buffercache_summary()` |
| 16 | `pg_stat_io` added (backend type × object × context; reads, writes, extends, hits, evictions, reuses, fsyncs; op counts). `pg_buffercache_summary()` added |
| 17 | Checkpointer columns leave `pg_stat_bgwriter` for `pg_stat_checkpointer` (`num_timed`, `num_requested`, `buffers_written`, restartpoints, write/sync time). `buffers_backend` / `buffers_backend_fsync` removed (rebuild from `pg_stat_io`) |
| 18 | `pg_stat_io` gets `read_bytes` / `write_bytes` / `extend_bytes` (multi-block I/O counted as one op, so divide bytes, as `get_bgwriter` does) and WAL rows (`object = 'wal'`). `pg_stat_wal` loses `wal_write` / `wal_sync` and their times (now in `pg_stat_io`). `pg_stat_checkpointer` adds `num_done`, `slru_written`. `pg_aios` lists in-use AIO handles |
| 19 | Assume the 18 layout until checked against the release |

Wait events (`pg_stat_activity.wait_event_type` / `wait_event`) exist in every version the farm runs; event names change between majors, so store them raw.

## Collector matrix

| Collector | 15 | 16 | 17 | 18+ |
|---|---|---|---|---|
| End: `test_bgwriter` (exists) | `pg_stat_bgwriter` | `pg_stat_bgwriter` ckpt/clean + `pg_stat_io` backend/extends | checkpointer + `pg_stat_io` op counts | checkpointer + `pg_stat_io` bytes |
| End: full `pg_stat_io` rows (`test_stat_io`) | — | op counts × `op_bytes` | op counts × `op_bytes` | bytes + WAL rows |
| End: `pg_stat_wal` (`test_stat_wal`) | full | full | full | records / FPI / bytes / buffers_full only |
| Per-second: checkpoint writes | `buffers_checkpoint` | `buffers_checkpoint` | `pg_stat_checkpointer.buffers_written` | same as 17 |
| Per-second: relation writes / extends | `buffers_backend` only | `pg_stat_io` ops | `pg_stat_io` ops | `pg_stat_io` bytes |
| Per-second: WAL bytes / fsyncs | `pg_stat_wal` | `pg_stat_wal` | `pg_stat_wal` | `pg_stat_wal` bytes + `pg_stat_io` WAL fsyncs |
| Per-second: I/O by source (`pg_io_*`, `pg_temp_bytes`) | — | — | — | `pg_stat_io` bytes split by source: writes by checkpointer / bgwriter / backend normal / backend rings / temp tables / WAL (all contexts), extends, reads by context, WAL reads; plus `pg_stat_database.temp_bytes` |
| Per-second: wait event counts | yes | yes | yes | yes |
| Per-second: busy non-client processes by wait (`pg_bwait_<backend_type>:<event>`) — parallel / I/O workers, autovacuum, checkpointer, WAL writer | — | — | — | yes |
| Per-second: `pg_stat_io` op counts and times (`pg_io_reads` / `_read_time_ms`, writes, writebacks, hits, evictions, reuses), WAL write / fsync time | — | — | — | yes |
| Per-second: checkpoint starts / finishes, write / sync time | — | — | — | `pg_stat_checkpointer` |
| Per-second: progress views (`pg_progress_<command>:<phase>` plus blocks / tuples done and total) for CREATE INDEX, CLUSTER, VACUUM, ANALYZE, COPY | — | — | — | yes |
| Per-second: `pg_aios` occupancy (`pg_aios_handles`, `pg_aios_bytes`) and handle-count histogram `pg_aios_<state>:<length>` | — | — | — | yes |
| Every 10 s: `buffers_dirty`, `usagecount_avg` | — | `pg_buffercache_summary()` | same | same |
| Every 10 s: buffers / dirty at each usage count (`pg_buffers_uc<N>`, `pg_buffers_dirty_uc<N>`) | — | `pg_buffercache_usage_counts()` | same | same |
| Every 10 s: changed `pg_stat_statements` rows per queryid (`test_statements_data`) | — | — | — | `util/metric-statements.sql` |
| Every 10 s: tables, indexes, and TOAST together — scans, buffer hits / reads, size (`test_statio_data`) | `util/metric-relations.sql` | same | same | same |

## Files

Per-second SQL can't reference a view or function that doesn't exist in that version — it fails at parse time even inside an untaken `CASE` — so each tier is its own file, picked by `SERVER_VERSION` where `benchwarmer` starts `timed-os-stats` (line ~504):

| File | Versions |
|---|---|
| `util/metric-query-15.sql` | 15 (current content + `pg_stat_bgwriter` checkpoint / backend writes, `pg_stat_wal`, wait events) |
| `util/metric-query-16.sql` | 16 |
| `util/metric-query-17.sql` | 17 |
| `util/metric-query.sql` | 18+ (newest stays the default name) |

All tiers move from `\watch 5` to `\watch 1`. The buffercache rows are a separate collector, `util/metric-buffercache.sql` (`\watch 10`, into `psql-buffercache.log`), started only on 16+ when `pg_buffercache` is installed in the test database. A query error ends `\watch`, so folding it into the main loop with a `CASE` gate would lose every per-second metric on a database without the extension.

Counters are emitted as raw cumulative values (simple SQL, same shape in every tier). `benchwarmer` runs `pg_stat_reset_shared` for `wal`, `bgwriter`, `io` (16+), and `checkpointer` (17+) before each test so they start near zero. Hosted servers may refuse the resets (superuser or a grant), so nothing depends on them: `test_bgwriter`, `test_stat_io`, and `test_stat_wal` are all end minus start snapshot (`util/stat-delta.sql` for the latter two), and viewers difference the per-second counters. Counter rows have `style = 'counter'` in `metrics_info`. On 18+, `pg_wal_written_bytes` (pg_stat_io WAL `write_bytes`) over `pg_wal_bytes` measures WAL page rewrites directly. The 18+ `pg_io_*` rows group writes and reads by source, the way `reports/io-accounting.sql` adds them: WAL is all contexts (`pg_io_write_wal`, includes segment init writes, as `reports/io-accounting.sql` counts it), extends are reported beside the stack and not added. Turning them into per-second rates — and the buffercache samples into fill / drain curves — is post-test delta analysis, which belongs in the viewer: the natural next step for `metview.py` and the `reports/*.py` plots, see [metview.md](metview.md).

`test_statements` is one `benchwarmer` query for every version: it reads `pg_stat_statements` through `to_jsonb()`, so columns that moved or appeared (17 renamed `blk_*_time` to `shared_blk_*_time`; 15 added `temp_blk_read_time` / `temp_blk_write_time`) come back NULL where the server lacks them instead of adding a per-version branch. Keep it that way: new per-version columns belong in the JSON lookup. Every statement with `calls >= 1` is saved, so one-shot `CREATE INDEX` / `CLUSTER` / CTAS rows carry their temp blocks and timings. The temp timings (needs `track_io_timing`) are a rough hint at how much temp I/O the page cache took: time per temp block near memory speed suggests the cache took it, near device speed that it hit the disks. They are a hint only. A temp write is timed when it enters the page cache, so a large sort file can show memory-speed writes and still reach disk (court set 66 `CREATE INDEX`: 2.8 GB/s write timing, yet about 2% of the temp writes absorbed); large sort files always end up on disk. `reports/io-accounting.sql` reports an absorbed share per test (`tmp_absorbed_pct`), a best-case, very rough estimate; what the I/O accounting establishes is that the counters add up to the disk totals.
New end-of-test tables go in `prequel.sql` and `init/resultdb.sql`; new metric names get `metrics_info` rows.

The PG18 additions (busy-process waits, op times, checkpoint starts, progress views, usage counts, `test_statements_data`) record I/O by source, who is waiting, Queue 1, and statement activity second by second in `test_metrics_data` and `test_statements_data`, so a finished test can be examined the way a live server would be. `util/metric-statements.sql` keeps the previous sample in a session temp table and emits only the queryids whose `calls` or `total_exec_time` moved; `benchwarmer` starts it on 18+ when `pg_stat_statements` is installed, and `metrics2csv` imports `psql-statements.log`. Collector queries, including their temp-table setup, carry a `/* pgbent-collector */` marker so their own `pg_stat_statements` entries are skipped both in the per-second stream and in the end-of-test `test_statements` snapshot. WAL timings need `track_wal_io_timing = on` (farm `conf/*/conf.d/logging.conf`).

`util/metric-relations.sql` is the over-time version of `test_statio`, rooted in `pg_class` so a table, its indexes, and its TOAST share one stream (`tablename` is the owning table for all three). Production databases can have hundreds or thousands of relations, so it keeps a sticky tracked set rather than dumping everything: the top 50 by blocks fetched, plus anything already tracked until it goes 10 minutes without moving. Only relations that moved or just entered are written. Each collection also writes a database total row (`relid` 0, `relkind` `d`) from `pg_stat_database`; total minus the tracked relations is "everything else", so the untracked tail and the system catalogs (left out by `oid >= 16384`, so the collectors' own lookups don't fill the set) are still accounted for. Sizes are a separate, slower measurement: `est_blocks` (`pg_class.relpages`) is free on every row but only as fresh as the last VACUUM / ANALYZE, and `size_bytes` (`pg_relation_size()`, a stat call per relation) is measured on entry and once a minute, NULL between. Counters are cumulative since `benchwarmer`'s `pg_stat_reset()`, so a relation's first row is its whole activity so far; viewers difference rows per `relid` and carry sizes forward. The `;`-then-`\watch` idiom runs the first collection twice in the same second; keep the last row per `relid` and second. `metrics2csv` imports only lines containing `|`, since `timed-os-stats` stamps psql's final blank line.

## Order

1. Full `pg_stat_io` and `pg_stat_wal` snapshots (direct WAL rewrite / FPI measurement; per-context splits for CTAS / VACUUM / scans).
2. Per-second checkpoint writes, relation writes / extends, WAL bytes / fsyncs (settles "was a checkpoint running" on traces like rising 8160 / 8204).
3. Per-second wait event counts.
4. 10 s `buffers_dirty` / `usagecount_avg` (first-queue plots, cache warm-up curve).
5. Progress views for CBC phases (PG18 tier, 2026-12-22).

Twilight rerun target: 1–3 at minimum, on 18 and 19.

Status (2026-12-22): 1–4 implemented and validated on court (set 62 PG16 ClickBench, set 63 PG18 CBC 400 GB, tests 678–686); `reports/io-accounting.sql` updated to prefer `test_stat_io` relation and WAL `write_bytes`. Next: twilight full-system rerun (OSM, four-face SELECT, ClickBench, CBC), then siren acceptance. The 15 and 17 tiers remain untested until a farm host runs those versions.

## I/O accounting findings (court validation, PG16 + PG18)

Court tests 678–686 (`nvme0n1`, `wal_level = minimal`, `fsync = off`, `shared_buffers = 48 GB`) tested the new counters against every workload shape in the original `reports/io-accounting.sql` model:

| Test | Ver | Script | Disk W (MB) | `test_stat_io` rel W | `test_stat_io` WAL W (`wal_lsn`) | `temp_bytes` | PG Acct W | Disk R (MB) | `test_stat_io` R |
|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 678 | 16 | `clickbench-load` | 65,921 | 68,742 | n/a (10) | 0 | 68,751 (104%) | 71,394 | 234 |
| 679 | 16 | `clickbench` | 27,543 | 0 | n/a (0) | 27,828 | 27,828 (101%) | 712,832 | 8,691,598 |
| 680 | 18 | `cbc-t00-ctas` | 481,572 | 481,771 | 0 (0) | 0 | 481,771 (100%) | 8,419 | 0 |
| 681 | 18 | `cbc-t01-vacuum` | 496,506 | 481,755 | 18,405 (14,590) | 0 | 500,160 (101%) | 481,548 | 481,989 |
| 682 | 18 | `cbc-t02-select-max` | 6,893 | 0 | 0 (0) | 0 | 0 | 1,445,318 | 1,445,205 |
| 683 | 18 | `cbc-t03-selectr` | 13,950 | 2 | 0 (0) | 0 | 2 | 1,448,103 | 1,445,043 |
| 684 | 18 | `cbc-t04-index` | 152,415 | 34 | 0 (0) | 68,914 | 68,948 (45%) | 621,488 | 481,645 |
| 685 | 18 | `cbc-t05-cluster` | 1,114,725 | 112 | 0 (0) | 545,978 | 546,090 (49%) | 1,531,786 | 963,131 |
| 686 | 18 | `cbc-t06-iselect-max` | 464 | 0 | 0 (0) | 0 | 0 | 2,946 | 1,380 |

What the new collectors closed or corrected in the accounting model:

- **WAL page rewrites measured directly on PG18+ (`test_stat_io` `object = 'wal'`).** On `cbc-t01-vacuum` (681), `test_stat_wal.wal_bytes` is 13,910 MB (185M records, 0 FPI), `tests.wal_written` (`pg_wal_lsn_diff`) is 14,590 MB (`1.05×`, page/segment headers), and `test_stat_io` WAL `write_bytes` is **18,405 MB** (`1.32×` `wal_bytes`, `1.26×` `wal_written`) even with `fsync = off` and zero `fsyncs`. Durable OLTP runs on twilight will read commit-flush amplification and `fsyncs` directly from `test_stat_io` instead of inferring them from residual `iostat` writes.
- **Checkpointer sync-queue absorption lag on `pg_stat_bgwriter.buffers_backend` (≤ PG16) avoided by `pg_stat_io`.** On 678 (`clickbench-load`, 68.8 GB `COPY FREEZE`, `SKIPINIT = 1`, `checkpoint_timeout = 3600 s`), `test_bgwriter.buffers_backend` reported only 49,153 MB (75% of disk writes). That is not a PG16 bug — it is how `CheckpointerShmem->num_backend_writes` has always worked in ≤ PG16 (`checkpointer.c`): backends queue sync requests (`max_requests = shared_buffers`), and when no checkpoint runs, the sleeping checkpointer only wakes and calls `AbsorbSyncRequests()` when `ForwardSyncRequest` hits `max_requests / 2` (`shared_buffers / 2` = 24 GiB = `3,145,728` blocks on court). Without an end-of-test `CHECKPOINT`, the trailing 19.6 GB (`< 24 GiB`) remained unabsorbed in `CheckpointerShmem` at test end (older PG16 `SKIPINIT = 1` CTAS rows on court show the same 24 GiB step quantization). `pg_stat_io` flushes directly from the backend at transaction end — which is why PG17 commit `74604a37f2` dropped `buffers_backend` from checkpointer stats — and `test_stat_io` on 678 captured all 68,742 MB (`67,496 MB` `bulkwrite` + `1,246 MB` `normal`); `get_bgwriter` and `util/metric-query-16.sql` now read backend writes from `pg_stat_io` on PG16+ too.
- **`CREATE INDEX` (684) and `CLUSTER` (685): `temp_bytes` undercounts parallel sorts by half (checked against PG18 source).**
  - `temp_bytes` is the file size at unlink (`fd.c` `ReportTemporaryFileUsage(path, st_size)`), not bytes written or read. `logtape.c` keeps all tapes of a sort in one file and recycles blocks as runs are consumed, so a merge pass rewrites the data without growing the file. Temp reads (`BufFileRead`) are not in `blks_read` or `pg_stat_io` at all.
  - A serial, non-random-access sort (`CLUSTER`'s heap sort) does its last merge on the fly (`mergeruns`: `LogicalTapeSetForgetFreeSpace`, `TSS_FINALMERGE`), so temp writes and reads are each 1× `temp_bytes`. A parallel worker cannot (`&& !WORKER(state)`): with more than one run it merges into a materialized result tape inside the same file, and the leader then reads that tape again. With one merge pass, temp writes and reads are each 2× `temp_bytes` for the parallel part.
  - With that rule the court runs close without fitted terms. `CREATE INDEX`: writes 2 × 68,914 (sort) + 13,698 (new index, from `pg_db_size`) + 34 = 151,560 MB vs 152,898 MB disk (99%); reads 481,645 (heap) + 2 × 68,914 = 619,473 MB vs 622,930 MB (99%). `CLUSTER`, splitting `temp_bytes` into 477,064 MB serial heap sort + 68,914 MB parallel index sort (assumed equal to 684's): writes 477,064 + 2 × 68,914 + 481,771 (new heap) + 13,698 + 112 = 1,110,473 MB vs 1,114,566 MB (99.6%); reads 963,131 + 477,064 + 2 × 68,914 = 1,578,023 MB vs 1,533,431 MB (103%, page cache serving part of the heap rescan).
  - Limits: the multiplier is 1× when a worker's share fits in memory (no merge) and 1 + passes if a worker needs more than one merge pass. The `test_*` tables don't record launched workers or merge passes, so `reports/io-accounting.sql` can't apply it automatically; `trace_sort` or `log_temp_files` per run would. Swap and leftover `Dirty` add a few GB of noise either way on these runs.
- **Queue 1 (`pg_buffers_dirty`) vs Queue 2 (OS `Dirty`) and swap (`so`/`si`) on read-only runs.** `pg_buffers_dirty` stayed capped at 16 MB throughout the 470 GB CTAS (`bulkwrite` ring `reuses = writes`, `evictions = 0`) and flat during the `SELECT` stages. The disk writes during read-only `select-max` (6,893 MB), `selectr` (13,950 MB), and `iselect-max` (464 MB) were prior-step `fsync = off` OS `Dirty` drain (`3,107 MB` on 682, `461 MB` on 686) plus `vmstat` swap-out onto `nvme0n1` (`3,722 MB` on 682, `13,858 MB` on 683; swap-in also explains `8,366 MB` of reads on 680 and `1,509 MB` on 686) caused by leaving the PG16 results cluster at `48 GB` `shared_buffers` alongside PG18's `48 GB` (`96 GB` total on a 128 GB single-disk host; `benchwarmer` now enforces `<= 1 GB` on `RESULTPORT` and no extra online clusters). On 678 (`clickbench-load`), the 71.4 GB `disk_r` is `\copy` reading `hits.tsv` from the same `nvme0n1`.
- **Per-second counter batching vs live traces.** Postgres flushes `pg_stat_io` and `pg_stat_wal` from backend-local `PendingIOStats` at transaction end or parallel worker exit (`pgstat_report_stat()`), so inside a single multi-minute utility statement (`COPY`, `CTAS`, `CREATE INDEX`, `CLUSTER`) those counters step at worker exit or commit rather than smoothly every second. `iostat`, `Dirty`, `pg_db_size`, `pg_buffers_dirty` (10 s), `pg_ckpt_buffers_written`, and `pg_wait_*` update live every second throughout. Under `io_method = worker`, `pg_stat_io` credits read bytes (`128 kB/op` on parallel `bulkread` and `vacuum`) to the issuing `client backend` / `background worker` (`io worker` rows stay empty), while `pg_wait_IO:AioIoCompletion` shows the backend wait.
