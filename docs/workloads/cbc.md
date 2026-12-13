---
layout: home
title: CBC Workload
permalink: /workloads/cbc
nav_order: 10
parent: Workloads
has_children: true
---

Complete Block Check (CBC) stresses multiple major parts of block I/O in the database using synthetic test data. It was developed against PostgreSQL 15 and uses CREATE TABLE AS, VACUUM, CREATE INDEX, and CLUSTER. Two simple but difficult to execute queries are run along the way, initially with a Sequential Scan. By the end one query should use a quick indexed lookup.

**Status: finished protocol.** The stage order, cache defense, sized heap, durable host-chart face, and one-client indexed proof are settled. CBC routinely surfaces trade-offs (seq-scan vs VACUUM/CLUSTER, AIO worker sizing, durability) that no other single test in this lab makes visible. Keep using it; do not densify the pipeline for their own sake.

To learn about the individual statements of CBC, how and why they work, see the [CBC Tutorial]({{ '/workloads/cbc/tutorial/' | relative_url }}).

CBC runs anywhere you have a `psql` client—hosted playgrounds, a laptop session, farm orchestration via `pgbench` / `wl/cbc`. That reach is wider than pgbench-shaped harnesses: if you can open SQL, you can run the check. It has even been run on Crunchy's web-based [Postgres Playground](https://www.crunchydata.com/developers/playground) to compare browser block performance.

The design reviewed the fastest parts of all the earlier workloads and picked out the statements that caused the most stress. Then they were arranged as a data pipeline designed to evade caching. CBC aims to include the hardest simple block workloads available, discovered by reviewing the highest I/O statements and sequences in other workloads and then tweaking them to be more difficult or comprehensive. The database size is the main input. Just like the pgbench database, 2–4× RAM works well for CBC.

## Background

I've evaluated many benchmark ideas that stress storage before, usually using `pgbench` to generate the test database and workload. When I was working on loading the Open Street Map data, I noticed that `CREATE TABLE AS` is really fast now, fast enough to be a load generator if you have a wide table to work with. And there is a wide table in the system views: `pg_settings` has a lot of columns of all sorts of data types, a lot more variation than the trivial `pgbench` tables.

## Why the order matters

Hosted PostgreSQL services give you no way to clear the operating system or database cache between steps. CBC is built so you do not need one: the order of the statements is the cache defense. With the database at 2–4× RAM, each step either writes brand new files or reads data the previous step pushed out of memory, so nothing a step leaves behind helps the next one.

| Step | What it does to the cache |
| --- | --- |
| `CREATE TABLE AS` | Writes fresh pages. There is nothing useful cached beforehand, and it leaves recently written data behind. |
| `VACUUM (FREEZE)` | The new table has no visibility map yet, so it reads the whole table and rewrites it. The table is larger than RAM, so the earliest pages are already evicted. |
| `max()` by `name`, no index | With no index the query has to scan the whole heap, in parallel. It runs twice in a row: the first run reads a heap larger than RAM, and the second shows how much of that the first left in cache. |
| Range select (`t03-selectr`) | Scans only the first part of the heap, which was evicted long ago. It is a cold sequential read, and the highest read-rate step. |
| `CREATE INDEX` | Another full pass over a table larger than RAM, then a sort and write for the index. |
| `CLUSTER` | Writes a new heap and index under new file nodes, so anything cached from before is dead. The reread of the old table is another cold pass. |
| `max()` by `name`, indexed | Runs last against the final layout. After `CLUSTER` the matching rows are one contiguous range, so it is a quick index lookup that reads that range from disk once; repeats are served from cache. |

That is why CBC works on hosted systems where `drop_caches` is not available, and why the results track the storage rather than whatever happened to be cached. The [storage throughput validation](#storage-throughput-validation) below is where the measured result belongs; the table there predates the current scripts and is being re-collected. VACUUM and CLUSTER are included deliberately as heavy block I/O paths that PostgreSQL has tuned for high performance. The VACUUM step runs with `FREEZE`, so on a freshly loaded table it benchmarks that specific kind of work (reading the whole heap and rewriting every page to freeze it and set the visibility map). It is not the general dead-row cleanup case, which is the one that gains from parallel vacuum workers; that belongs in a separate test.

## What each stage exercises

CBC is also a tour of which parts of PostgreSQL use parallel workers. Regular queries go through the planner and executor, which can spread a scan across workers. Utility commands (`VACUUM`, `CLUSTER`, `CREATE INDEX`) do not use that machinery, so each one is parallel only if it was given its own parallel implementation. That makes the stages respond very differently to worker settings:

| Stage | Kind | Parallel behavior | What limits it |
| --- | --- | --- | --- |
| `CREATE TABLE AS` | Query that writes a table | Single process. One backend generates every row and writes the table. | That one process's CPU, so the drive sees write bursts as the OS flushes, not a steady stream. |
| `VACUUM (FREEZE)` | Utility | Not parallel here. Parallel vacuum workers help with index cleanup, and there is no index yet. | Reads the whole table, rewrites every page, and WAL-logs them. Deep drive queue, low CPU. |
| `max()`, no index (`t02`) | Query | Parallel **sequential** scan, up to `max_parallel_workers_per_gather` workers. | Workers and the read path. The highest sustained read rate in CBC — **only while there is no usable index**. |
| Range select (`t03` / `selectr`) | Query | Parallel scan over the first part of the heap. | Same class of cold sequential read as pre-index `t02`; the face used for read-ahead / seq-scan grids. |
| `CREATE INDEX` | Utility with its own parallel build | Workers scan and sort, up to `max_parallel_maintenance_workers`. | CPU in the sort workers. Only the leader writes the final index. |
| `CLUSTER` | Utility | Single process. There is no parallel implementation. | One process reading the old table and writing a new copy. |
| `max()` after index (`t02` re-run, or `t06`) | Query | **Bitmap index + bitmap heap scan** on `by_name` for the same `t02` SQL; `t06` is the cheap indexed lookup face. | Not a seq-scan mark. Re-running `t02` after `CREATE INDEX` / `CLUSTER` is a different measurement (see below). |

Two practical consequences. Adding workers moves the pre-index `t02`, `t03` and `CREATE INDEX` results, and leaves the single-process stages alone; a worker sweep is only informative for those three. And when the I/O method is `worker`, reads are issued by the I/O worker processes on behalf of the backend, so a per-process view shows the parallel workers with almost no disk read while the I/O workers carry the traffic. The system-level `iostat` trace is the right place to read throughput.

## Enough mix to check a tune

The usual small set — `pgbench` SELECT plus the built-in TPC-B-like mix — is easy to overtune. A knob that wins one of those two throws the rest of the system off, and the pair will not say so, because both statements are the same narrow shape. The failure mode is fragility: the tune looks best on the statements you scored and breaks on the ones you did not. CBC is finally doing the job it was built for here. The pipeline is short enough to run **by itself**, with no other benchmark, and still say whether a basic tune is working.

The check is not one peak. `selectr` and `CLUSTER` are the headline rates, and `VACUUM (FREEZE)` plus a `pgbench` database build time sit next to them. Those stages do not want the same thing. A worker/gather pair that lifts `CLUSTER` can leave the scan flat or slower; a durability change that looks like a write win on `VACUUM` is a different face, not a faster machine. Overfitting one stage shows up as a loss on another, which a one-query synthetic never reports.

The AIO worker path is the live example: on a durable PCIe 5.0 matrix it raises CLUSTER (write / read-write mix) and drops `selectr` at max disk throughput. That scan regression is rare outside a bare-metal NVMe lab. Accepting the tradeoff is fine; scoring only the stage that went up is not.

**Do not confuse post-index `t02` with the seq-scan mark.** The `t02` script is always `SELECT max(sourceline) … WHERE name='shared_buffers'`. Before `by_name` exists that is a sequential heap scan. After `CREATE INDEX` / `CLUSTER`, the planner switches to a bitmap index scan plus bitmap heap scan — near-zero sustained disk in the Court read-ahead sweep, and no read-ahead story. Re-running `t02` on the finished CBC table is still cheap and useful as **opportunistic regression coverage of bitmap scans** (a slowdown bug there would likely show up), but it is **not calibrated** as a mark and has not yet caught a real problem. Seq-scan / storage-throughput work uses **`t03` (`selectr`)** and the **pre-index** `t02` from the reference pipeline. `t06` is the indexed-lookup proof: **one client** is enough to show the index path is live. Multi-client iselect ladders have not earned a published use yet.

### First measurements: twilight, PG19

The first run of the current scripts, on twilight (Core i5-13600K, Fury G5, PG19.0, `wal_level=minimal`, `fsync=off`, 8 workers per gather and for maintenance, `io_method=worker`), at a size of 256 that produced a 317 GB database (326 GB with the index). It was run before the tune and trim step existed, so it is the untuned baseline. Total time was about 1 hour 50 minutes.

| Stage | Time | Data moved | Peak read or write |
| --- | --- | --- | --- |
| `CREATE TABLE AS` | 657 s | 315 GB written | 7.2 GB/s write |
| `VACUUM (FREEZE)` | 571 s | 317 GB read, 635 GB written | 4.8 GB/s write |
| `max()`, no index, 1 client | 46.5 s per query | 949 GB read over 3 queries | 9.0 GB/s read (7.0 GB/s average) |
| `CREATE INDEX` | 299 s | 310 GB read, 97 GB written | 8.8 GB/s read plus write |
| `CLUSTER` | 950 s | 376 GB read, 421 GB written | 6.1 GB/s write |
| `max()`, indexed, 1 client | 3.7 s per query | cached after the first second | |

What these show:

* **The index works as designed.** The same query takes 46.5 s with a sequential scan and 3.7 s after the index and `CLUSTER`, about 12.6 times faster. One indexed client is enough for that proof. Extra iselect clients go CPU-bound quickly; those TPS curves have not become a published mark.
* **Peak seconds are not stage rates.** `CREATE TABLE AS` peaked at 7.2 GB/s but averaged 0.48 GB/s over its 657 s, because one process generating about 1.1 billion rows is the limit and the writes arrive in bursts. The reports show the best second on the busiest device; read it next to the stage's time and data moved.
* **`VACUUM (FREEZE)` writes about twice the table.** Even at `wal_level=minimal` it logged 341 GB of WAL (full-page images of every page) on top of rewriting the 317 GB heap.
* **Single-process stages look single-process.** `CREATE TABLE AS` and `CLUSTER` average 6–8% CPU busy on 20 threads, about one to two threads. `VACUUM` has a deep drive queue (`aqu-sz` about 27) with low CPU. The unindexed select peaks at 61% of the drive's rated read speed with the CPU 77% busy.
* **The unindexed selects do not scale with clients.** This first run swept clients for `t02` and `t03` too. At this size a single query takes longer than the 120 s `RUNTIME`, so each cell was mostly one query per client, slower per query as clients were added. Concurrent scans of one large table share reads and compete for the same worker pool, so the sweep is not a useful scaling curve. The driver runs `t02`, `t03`, and `t06` at 1 client by default.

## Example collector output

Here's a lightly formatted example via the collector script. Hardware is AMD 7700X processor, 128GB RAM, SK41 2TB SSD; times are in milliseconds, sizes in bytes, disk rates in MB/s. This sample is from an earlier version of the script that built the index before running the selects. The collector now follows the [tutorial]({{ '/workloads/cbc/tutorial/' | relative_url }}) order, with `CREATE_INDEX` listed after `SELECT_r`:

```
SERVER        siren
CREATE_TABLE  33116.420
VACUUM        9293.740
CREATE_INDEX  36316.109
SELECT_u1     832.447
SELECT_b      209.221
SELECT_r      2443.925
CLUSTER       87918.913
SELECT_u2     81.555
SELECT_c      80.997
SIZE_T        21837168640
SIZE_I        636223488
READ_RATE     2277.521
WRITE_RATE    2279.278
```

The READ/WRITE_RATE figures come from the VACUUM command and only apply to that line. During benchmark development, that command was frequently the highest-rate step. Note that this server was configured for performance rather than reliability, with WAL and all normal sync work disabled. In a default configuration vacuum work will usually hit a WAL bottleneck before it stresses CPU and disk to the extent this sample does.

## psql driver

You can run CBC in command-line `psql` like this:

```bash
psql -d $DB -v scale=$SIZEDB -ef tests/cbc/cbc-psql.sql > $OUTBASE.log 2>&1
```

For testing in a browser `psql` like the Crunchy PostgreSQL Playground, put the scale number in manually instead:

```sql
\set SIZEGB 1
```

## CLI collector driver

The program includes a standalone results collector script named `tests/cbc/cbc` that runs the benchmark and saves to a text file in the `results/` directory.

Inputs:

* Database size in GB. Defaults to 20.

Output is in the key/value style, shown as an example above.

## pgbench driver

The workload runs in `pgbench` utilizing its scale setting. To make this compatible with using `pgbench-tools` to monitor each step, the pieces are split into individual files, also allowing execution by multiple clients. Currently that includes:

```
cbc-t00-ctas.sql    cbc-t01-vacuum.sql    cbc-t02-select-max.sql
cbc-t03-selectr.sql    cbc-t04-index.sql    cbc-t05-cluster.sql
```

(All under `tests/cbc/`.)

Here's a manual run of the benchmark steps using `pgbench` to monitor each step:

```bash
createdb cbc
psql -d cbc -c "DROP TABLE cbc_data"
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t00-ctas.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t01-vacuum.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t02-select-max.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t02-select-max.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t03-selectr.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t04-index.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t05-cluster.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t02-select-max.sql cbc
pgbench -n -t 1 -c 1 -s 20 -f tests/cbc/cbc-t02-select-max.sql cbc
```

Many of these steps can only run once. The main SELECT query can of course be run in parallel. This example starts 4 clients running it for 120 seconds, same as the automated workload because that's usually enough to observe heat issues:

```bash
pgbench -n -T 120 -c 4 -s 20 -f tests/cbc/cbc-t02-select-max.sql cbc
```

Note that while the other methods of running CBC allow fractions of a GB for the size setting, `pgbench` scales must be integers of 1 or larger. To test under 1GB configurations with `pgbench` you'd need to adjust the way the input scale is handled.

## Automated workload driver

A pgbench CBC workload driver at `wl/cbc` is available to make it easier to run every step with individual metrics collection. `pgbench-tools` workloads generate a series of configuration files, run each test with `pgbench`, and save the results into a results database for analysis.

```bash
./wl/cbc 384                                   # size in GB; new set; t06 at 1 client
SETCLIENTS="1 2 4 8" ./wl/cbc 384              # optional iselect dig only
SKIP_NEWSET=1 ./wl/cbc 384                     # append to the current set
```

The driver keeps the step order exactly as above, and follows the same conventions as the other farm workloads: it starts a new set (`SKIP_NEWSET=1` appends), writes fresh `params` for every step, and posts one `util/notify-done` message when the whole series finishes (`SKIP_NOTIFY=1` suppresses it). It always uses a dedicated `cbc` database (created if missing, with `pg_buffercache` and `pg_stat_statements` installed) so CBC and pgbench do not share one catalog and either side can be dropped without eating the other's disk. Override with `CBC_DB=othername` only when you need a second CBC instance on the same cluster. If `CREATE TABLE AS`, `VACUUM`, `CREATE INDEX` or `CLUSTER` fails, the later steps are skipped, since they need that table. A failed select cell is counted and the series continues. The unindexed selects (`t02`, `t03`) run at `SCANCLIENTS` (default 1): extra clients do not scale on a sequential scan of one large table, so only one is useful. Indexed `t06` is **one client for `RUNTIME` seconds** (default 120) — one timed proof that the index path works. Not a client ladder and not a `SETTIMES` multi-pass; a mid-run driver replace once duplicated the ladder in set 168 (two rows per client) — that was an artifact, not the protocol.

**Farm cleanup after this change.** Older CBC runs wrote a `settings_loop` table into the pgbench `TESTDB`. That mix is what made disk reclaim painful. After pulling this driver, reclaim space once by hand in the pgbench database (`DROP TABLE IF EXISTS settings_loop CASCADE;` — indexes and toast go with it), then treat CBC as its own database: `dropdb cbc` when a series is finished, `./wl/cbc …` creates it again next time. New runs build `cbc_data` inside `cbc`, not in `TESTDB`.

`wl/cbc` runs with `SKIPINIT=1`. Without it, `benchwarmer` runs a `vacuum` and `checkpoint` after every step, which does VACUUM work before the `t01` step and re-warms or flushes the cache. That undoes the designed order, and the `psql` driver has no such cleanup either. Older CBC history (for example twilight set 92) was collected with `SKIPINIT=0`, and `SKIPINIT=0 ./wl/cbc` reproduces it.

On Linux the first step is `sudo /usr/local/bin/pgbent_tune` (governor, readahead, NVMe interrupt coalescing, and `fstrim`). The trim is required for repeatable write results: the drive's state from earlier runs otherwise shows up in the CTAS, index build and CLUSTER rates. The driver stops if `pgbent_tune` is missing or fails. `SKIP_TUNE=1` runs untuned on purpose, and the set description then ends in "untuned" (a tuned run ends in "pgbent_tune"), so the two can be compared. Darwin has no `pgbent_tune`, so the step is skipped there. Twilight set 163 was run before this step existed and was not tuned first.

A sample report at `reports/cbc-best.sql` shows the best cell per server, size and script, listed by total throughput and then by write throughput. Each cell reports its peak read, write and total MB/s on its busiest disk, plus peak package watts, and the IO-worker knobs (`io_method`, `io_min_workers`, `io_max_workers`). On PG18 the single `io_workers` setting is shown in both min and max columns. Cells without package power data are excluded, which filters out older runs and ones that did not collect completely. On the Mac this is only `disk0` combined throughput, since `iostat` there doesn't separate reads from writes.

The workload version of CBC also includes a second copy of the `cbc-t02-select-max` script labeled to distinguish the runs after the index exists. The test itself is identical; the script name is simply `cbc-t06-iselect-max` instead for identification and sorting.

## Storage throughput validation

> **Being re-collected.** The table below was produced by an earlier version of the scripts that built the index before the selects (not the tutorial order) and by a results report that computed the read and write peaks incorrectly. Treat it as history, not as a reference. Current-script results will replace it.

To prove that CBC is effective at stressing system storage, four test systems were used:

* MacBook Pro 16: M1 Pro CPU, 16GB RAM, 1TB SSD
* MacBook Air 15: M2 CPU, 8GB RAM, 512GB SSD
* AMD Ryzen 7700X: 128GB RAM, 2TB SK41 SSD
* AMD Ryzen 5950X: 128GB RAM, 2TB Inland Performance PCI 4.0 SSD

Tests tried a range of sizes, and as usual for benchmarking like this 3–4× RAM was enough to reach maximum speed in most tests.

| CPU | RAM | DB GB | Script | Metric | Best | Max | % Max |
| --- | --- | --- | --- | --- | --- | --- | --- |
| M1 Pro | 16 | 32 | ctas | R+W | 5107 | 5263 | 97% |
| M2 Air | 8 | 20 | t00-ctas | R+W | 2556 | 3238 | 79% |
| R9 5950X | 128 | 384 | selectr | read | 4709 | 5000 | 94% |
| R9 5950X | 128 | 256 | t00-ctas | write | 4072 | 4300 | 95% |
| R7 7700X | 128 | 384 | selectr | read | 6240 | 7000 | 89% |
| R7 7700X | 128 | 384 | t00-ctas | write | 6529 | 6500 | 100% |

On the Mac, disk I/O data collected with `iostat` groups read and write operations into one total. In theory then, the M1 Pro capable of 5263MB/s writes and slightly higher reads has a true theoretical max combined value of over 10GB/s.

Here though, max values for the Mac systems only reflect the one I/O operation that the tests involved exercise. For example, `t00-ctas` only generates write traffic. The max possible on that test is the system's best write speed, not the max possible for the combined R+W metric being measured.

Some other systems were lightly tested as well, and only the systems with strong thermal activity throttling failed to reach the 90% goal development aimed at. The passive cooling of the Mac M2 Air, for example, makes it extremely hard to reach maximum I/O rates within its thermal constraints.

## Credits

`cbc` was developed by Greg Smith as part of the PostgreSQL regression testing effort at Crunchy Data. The scripts are being initially released as part of the `pgbench-tools` repository.

## Dedication

Greg's benchmark lab names its servers for a **hardware cue that also matches a song or album** (see [Hostnames]({{ '/platform/new-farm-server/#hostnames' | relative_url }})). The AMD AM5 7700X system used for this development was named for "Siren Song" on the 1993 Alan Parsons album *Try Anything Once*, written by Alan Parsons Project guitarist Ian Bairnson with composer Frank Musker. Ian passed away in April of 2023 just as `cbc` validation started on siren. Ian was Greg's friend and he went out at the top! Ian played on Kate Bush's first hit, and her "Running Up That Hill (A Deal with God)" (with APP drummer Stuart Elliott) featured prominently in Season 4 of the hit show *Stranger Things*. That brought the song smashing back to the radio internationally and filled Ian's last year with press coverage.
